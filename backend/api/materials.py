import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from backend.database import BASE_DIR, SessionLocal
from backend.dependencies.auth import verify_student_ownership
from backend.models import Student, StudyMaterial, Subject
from backend.rag import add_document_to_index, remove_document_from_index
from backend.schemas.material import StudyMaterialResponse
from backend.services.storage import get_storage_backend

router = APIRouter(
    prefix="/students/{student_id}/materials",
    tags=["Study Materials"],
    dependencies=[Depends(verify_student_ownership)],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _sanitize_filename(filename: str) -> str:
    base_name = Path(filename or "document.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", base_name).strip()
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned or "document.pdf"


def _to_response(material: StudyMaterial, subject: Subject | None) -> StudyMaterialResponse:
    return StudyMaterialResponse(
        id=material.id,
        student_id=material.student_id,
        subject_id=material.subject_id,
        subject_name=subject.name if subject else None,
        subject_code=subject.subject_code if subject else None,
        document_name=material.document_name,
        file_path=material.file_path,
        file_size=material.file_size,
        page_count=material.page_count,
        chunk_count=material.chunk_count,
        status=material.status,
        error_message=material.error_message,
        uploaded_at=material.uploaded_at,
    )


@router.get("/", response_model=list[StudyMaterialResponse])
def list_study_materials(
    student_id: int,
    db: Session = Depends(get_db)
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")

    subjects = {
        s.id: s
        for s in db.query(Subject).filter(Subject.student_id == student_id).all()
    }
    materials = (
        db.query(StudyMaterial)
        .filter(StudyMaterial.student_id == student_id)
        .order_by(StudyMaterial.uploaded_at.desc(), StudyMaterial.id.desc())
        .all()
    )

    return [_to_response(m, subjects.get(m.subject_id)) for m in materials]


@router.post("/upload", response_model=StudyMaterialResponse)
async def upload_study_material(
    student_id: int,
    subject_id: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")

    subject = db.query(Subject).filter(
        Subject.id == subject_id,
        Subject.student_id == student_id
    ).first()
    if subject is None:
        raise HTTPException(status_code=404, detail="Subject not found for this student")

    original_name = Path(file.filename or "").name
    if not original_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF documents are supported")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty")

    file_hash = hashlib.sha256(file_bytes).hexdigest()

    existing = db.query(StudyMaterial).filter(
        StudyMaterial.student_id == student_id,
        StudyMaterial.file_hash == file_hash
    ).first()
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Duplicate document: '{existing.document_name}' has already been imported"
        )

    storage = get_storage_backend(BASE_DIR)
    subject_folder = re.sub(
        r"[^A-Za-z0-9_-]",
        "_",
        subject.subject_code or f"subject_{subject.id}"
    )
    safe_name = _sanitize_filename(original_name)
    storage_key = f"knowledge_base/documents/student_{student_id}/{subject_folder}/{safe_name}"
    if storage.exists(storage_key):
        storage_key = f"knowledge_base/documents/student_{student_id}/{subject_folder}/{file_hash[:8]}_{safe_name}"

    stored_path = storage.save_bytes(storage_key, file_bytes)

    material = StudyMaterial(
        student_id=student_id,
        subject_id=subject_id,
        document_name=original_name,
        file_path=stored_path,
        file_hash=file_hash,
        file_size=len(file_bytes),
        page_count=0,
        chunk_count=0,
        status="processing",
        error_message=None,
        uploaded_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(material)
    db.commit()
    db.refresh(material)

    try:
        with storage.open_local_path(stored_path) as local_pdf_path:
            page_count, chunk_count = add_document_to_index(
                pdf_path=local_pdf_path,
                document_id=material.id,
                document_name=material.document_name,
                subject_id=subject.id,
                subject_name=subject.name,
                base_dir=BASE_DIR,
            )
        material.page_count = page_count
        material.chunk_count = chunk_count
        material.status = "indexed"
        material.error_message = None
        db.commit()
        db.refresh(material)
    except Exception as exc:
        storage.delete(stored_path)
        material.status = "failed"
        material.error_message = str(exc)
        db.commit()
        db.refresh(material)

    return _to_response(material, subject)


@router.delete("/{material_id}")
def delete_study_material(
    student_id: int,
    material_id: int,
    db: Session = Depends(get_db)
):
    material = db.query(StudyMaterial).filter(
        StudyMaterial.id == material_id,
        StudyMaterial.student_id == student_id
    ).first()
    if material is None:
        raise HTTPException(status_code=404, detail="Study material not found")

    removed_chunks = remove_document_from_index(
        document_id=material.id,
        document_name=material.document_name,
        base_dir=BASE_DIR,
    )

    storage = get_storage_backend(BASE_DIR)
    storage.delete(material.file_path)

    db.delete(material)
    db.commit()

    return {
        "message": "Study material removed successfully",
        "material_id": material_id,
        "removed_chunks": removed_chunks,
    }
