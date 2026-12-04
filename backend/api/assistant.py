import asyncio
import requests
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import BASE_DIR, SessionLocal
from backend.dependencies.auth import verify_student_ownership
from backend.models import Student, StudyMaterial, Subject
from backend.rag import (
    build_context,
    generate_answer,
    load_rag_resources,
    retrieve_context,
)
from backend.schemas.assistant import (
    AssistantAnswerResponse,
    AssistantQuestionRequest,
    SourceReference,
)
from backend.services.rate_limit import make_rate_limit_dependency
from decision_engine.daily_advisor import analyze_daily_decision
from decision_engine.intent import (
    explain_decision_with_llm,
    format_deterministic_explanation,
    is_decision_query,
)

router = APIRouter(
    prefix="/students/{student_id}/assistant",
    tags=["AI Assistant"],
    dependencies=[Depends(verify_student_ownership)],
)
_assistant_rate_limit = make_rate_limit_dependency("assistant_ask", max_requests=20, window_seconds=60)

# Empirically chosen from FAISS cosine similarity testing on all-MiniLM-L6-v2:
# off-topic queries scored <= 0.1576, while supported Physics queries scored >= 0.2716.
MIN_SIMILARITY_SCORE = 0.20

_REFUSAL_PHRASES = (
    "does not contain",
    "do not contain",
    "not mentioned in the",
    "not provided in the",
    "no information about",
    "not covered in the",
    "cannot answer this",
    "can't answer this",
    "not supported by the",
    "insufficient information",
)


def _is_refusal_answer(answer_text: str) -> bool:
    lowered = answer_text.lower()
    return any(phrase in lowered for phrase in _REFUSAL_PHRASES)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _deduplicate_sources(
    retrieved_chunks: list[dict],
    subjects_by_id: dict[int, Subject],
) -> list[SourceReference]:
    seen: set[tuple[str, str | None, int]] = set()
    sources: list[SourceReference] = []

    for chunk in retrieved_chunks:
        doc_name = chunk.get("document_name") or "Uploaded Study Material"
        subj_id = chunk.get("subject_id")
        subj_name = chunk.get("subject_name") or (
            subjects_by_id[subj_id].name if subj_id in subjects_by_id else None
        )
        page_num = int(chunk["page_number"])
        key = (doc_name, subj_name, page_num)
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            SourceReference(
                document_name=doc_name,
                subject_name=subj_name,
                page_number=page_num,
                similarity_score=round(float(chunk["similarity_score"]), 4),
            )
        )

    return sources


@router.post(
    "/ask",
    response_model=AssistantAnswerResponse,
    dependencies=[Depends(_assistant_rate_limit)],
)
async def ask_study_assistant(
    student_id: int,
    payload: AssistantQuestionRequest,
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")

    subjects_by_id = {
        s.id: s
        for s in db.query(Subject).filter(Subject.student_id == student_id).all()
    }

    selected_subject = None
    if payload.subject_id is not None:
        selected_subject = subjects_by_id.get(payload.subject_id)
        if selected_subject is None:
            raise HTTPException(
                status_code=404,
                detail="Subject not found for this student",
            )

    if is_decision_query(payload.question):
        decision = analyze_daily_decision(db, student_id)
        try:
            explanation = await asyncio.to_thread(
                explain_decision_with_llm,
                payload.question,
                decision,
            )
            if not explanation:
                explanation = format_deterministic_explanation(decision)
        except Exception:
            explanation = format_deterministic_explanation(decision)

        return AssistantAnswerResponse(
            student_id=student_id,
            question=payload.question,
            subject_id=payload.subject_id,
            response_type="decision",
            answer=explanation,
            grounded=True,
            sources=[],
            decision=decision,
        )

    allowed_doc_ids = {
        row[0]
        for row in db.query(StudyMaterial.id)
        .filter(
            StudyMaterial.student_id == student_id,
            StudyMaterial.status == "indexed",
        )
        .all()
    }

    try:
        model, index, chunks = await asyncio.to_thread(load_rag_resources, BASE_DIR)
        retrieved_chunks = await asyncio.to_thread(
            retrieve_context,
            payload.question,
            model,
            index,
            chunks,
            payload.top_k,
            payload.subject_id,
            allowed_doc_ids,
        )
    except HTTPException:
        raise
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Study material index is unavailable: {exc}",
        )
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Failed to load study material search resources.",
        )

    relevant_chunks = [
        chunk
        for chunk in retrieved_chunks
        if float(chunk.get("similarity_score", 0.0)) >= MIN_SIMILARITY_SCORE
    ]

    if not relevant_chunks:
        if selected_subject is not None:
            no_data_msg = (
                f"I could not find supporting information in your {selected_subject.name} "
                "study materials to answer this question."
            )
        else:
            no_data_msg = (
                "I could not find supporting information in your uploaded study materials "
                "to answer this question."
            )
        return AssistantAnswerResponse(
            student_id=student_id,
            question=payload.question,
            subject_id=payload.subject_id,
            answer=no_data_msg,
            grounded=False,
            sources=[],
        )

    context = build_context(relevant_chunks)

    try:
        answer_text = await asyncio.to_thread(
            generate_answer,
            payload.question,
            context,
        )
    except requests.exceptions.Timeout:
        raise HTTPException(
            status_code=504,
            detail="The AI assistant timed out while generating an answer. Please try again.",
        )
    except requests.exceptions.ConnectionError:
        raise HTTPException(
            status_code=503,
            detail="The local AI service is currently unavailable. Please ensure it is running and try again.",
        )
    except requests.exceptions.HTTPError:
        raise HTTPException(
            status_code=502,
            detail="The AI service returned an error while generating an answer.",
        )
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while generating the answer.",
        )

    cleaned_answer = answer_text.strip()
    if _is_refusal_answer(cleaned_answer):
        return AssistantAnswerResponse(
            student_id=student_id,
            question=payload.question,
            subject_id=payload.subject_id,
            answer=cleaned_answer,
            grounded=False,
            sources=[],
        )

    sources = _deduplicate_sources(relevant_chunks, subjects_by_id)

    return AssistantAnswerResponse(
        student_id=student_id,
        question=payload.question,
        subject_id=payload.subject_id,
        answer=cleaned_answer,
        grounded=True,
        sources=sources,
    )
