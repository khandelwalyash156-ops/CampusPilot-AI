import faiss
import numpy as np
import os
import pickle
import re
import threading
import pymupdf

from pathlib import Path
from sentence_transformers import SentenceTransformer

from backend.services.llm import chat_completion

EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384

_model_lock = threading.Lock()
_index_lock = threading.Lock()
_cached_model: SentenceTransformer | None = None


def get_rag_paths(base_dir: Path | None = None) -> tuple[Path, Path, Path]:
    root = base_dir or Path(__file__).resolve().parent.parent
    docs_dir = root / "knowledge_base" / "documents"
    env_vector_dir = os.getenv("CAMPUSPILOT_VECTOR_DB_DIR", "").strip()
    vector_db_dir = (
        Path(env_vector_dir)
        if (env_vector_dir and base_dir is None)
        else root / "knowledge_base" / "vector_db"
    )
    index_path = vector_db_dir / "physics_index.faiss"
    chunks_path = vector_db_dir / "physics_chunks.pkl"
    return docs_dir, index_path, chunks_path


def get_embedding_model(model_name: str = EMBEDDING_MODEL_NAME) -> SentenceTransformer:
    global _cached_model
    with _model_lock:
        if _cached_model is None:
            try:
                _cached_model = SentenceTransformer(model_name, local_files_only=True)
            except Exception:
                _cached_model = SentenceTransformer(model_name)
        return _cached_model


def extract_text_from_pdf(pdf_path: str | Path) -> list[dict]:
    pdf_path = Path(pdf_path)

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError("Only PDF files are supported")

    extracted_pages = []

    with pymupdf.open(pdf_path) as document:
        for page_number, page in enumerate(document, start=1):
            text = page.get_text().strip()
            if text:
                extracted_pages.append({
                    "page_number": page_number,
                    "text": text
                })

    if not extracted_pages:
        raise ValueError("No extractable text found in this PDF")

    return extracted_pages


def correct_extracted_text(text: str) -> str:
    pattern = r"d\s+eE\s+v\s+m\s*\s*="
    corrected_formula = "v_d = (e * E * tau) / m"
    return re.sub(pattern, corrected_formula, text)


def chunk_text(
    pages: list[dict],
    chunk_size: int = 500,
    overlap: int = 100,
    document_id: int | None = None,
    document_name: str | None = None,
    subject_id: int | None = None,
    subject_name: str | None = None,
    start_chunk_id: int = 1,
) -> list[dict]:
    if chunk_size <= 0:
        raise ValueError("Chunk size must be positive")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Overlap must be smaller than chunk size")

    chunks = []
    chunk_id = start_chunk_id

    for page in pages:
        corrected_text = correct_extracted_text(page["text"])
        words = corrected_text.split()
        start = 0

        while start < len(words):
            end = start + chunk_size
            chunk_words = words[start:end]

            chunk_entry = {
                "chunk_id": chunk_id,
                "page_number": page["page_number"],
                "text": " ".join(chunk_words),
            }
            if document_id is not None:
                chunk_entry["document_id"] = document_id
            if document_name is not None:
                chunk_entry["document_name"] = document_name
            if subject_id is not None:
                chunk_entry["subject_id"] = subject_id
            if subject_name is not None:
                chunk_entry["subject_name"] = subject_name

            chunks.append(chunk_entry)
            chunk_id += 1

            if end >= len(words):
                break

            start = end - overlap

    return chunks


def generate_embeddings(
    chunks: list[dict],
    model_name: str = EMBEDDING_MODEL_NAME
):
    if not chunks:
        raise ValueError("No text chunks provided")

    model = (
        get_embedding_model(model_name)
        if model_name == EMBEDDING_MODEL_NAME
        else SentenceTransformer(model_name)
    )

    texts = [chunk["text"] for chunk in chunks]
    embeddings = model.encode(
        texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False
    )

    return embeddings


def build_vector_index(embeddings):
    if embeddings is None or len(embeddings) == 0:
        raise ValueError("No embeddings provided")

    embeddings = embeddings.astype("float32")
    dimension = embeddings.shape[1]
    index = faiss.IndexFlatIP(dimension)
    index.add(embeddings)
    return index


def search_chunks(
    query: str,
    model,
    index,
    chunks: list[dict],
    top_k: int = 3,
    subject_id: int | None = None,
    allowed_document_ids: set[int] | None = None,
) -> list[dict]:
    if not query.strip():
        raise ValueError("Search query cannot be empty")

    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    if index.ntotal == 0 or not chunks:
        return []

    if allowed_document_ids is not None and len(allowed_document_ids) == 0:
        return []

    query_embedding = model.encode(
        [query],
        convert_to_numpy=True,
        normalize_embeddings=True
    ).astype("float32")

    needs_filter = subject_id is not None or allowed_document_ids is not None
    search_k = index.ntotal if needs_filter else min(top_k, index.ntotal)
    scores, indices = index.search(query_embedding, search_k)

    results = []
    for score, chunk_index in zip(scores[0], indices[0]):
        if chunk_index == -1 or chunk_index >= len(chunks):
            continue

        chunk = chunks[chunk_index]
        if allowed_document_ids is not None and chunk.get("document_id") not in allowed_document_ids:
            continue
        if subject_id is not None and chunk.get("subject_id") != subject_id:
            continue

        results.append({
            "chunk_id": chunk["chunk_id"],
            "page_number": chunk["page_number"],
            "document_id": chunk.get("document_id"),
            "document_name": chunk.get("document_name"),
            "subject_id": chunk.get("subject_id"),
            "subject_name": chunk.get("subject_name"),
            "similarity_score": float(score),
            "text": chunk["text"]
        })

        if len(results) >= top_k:
            break

    return results


def save_vector_index(index, save_path):
    save_path = Path(save_path)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = save_path.with_suffix(save_path.suffix + ".tmp")
    faiss.write_index(index, str(tmp_path))
    os.replace(tmp_path, save_path)
    return save_path


def load_vector_index(index_path):
    index_path = Path(index_path)
    if not index_path.exists():
        raise FileNotFoundError(f"Vector index not found: {index_path}")
    return faiss.read_index(str(index_path))


def save_chunks(chunks, save_path):
    save_path = Path(save_path)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = save_path.with_suffix(save_path.suffix + ".tmp")
    with open(tmp_path, "wb") as file:
        pickle.dump(chunks, file)
    os.replace(tmp_path, save_path)
    return save_path


def load_chunks(file_path):
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Chunk metadata not found: {file_path}")
    with open(file_path, "rb") as file:
        return pickle.load(file)


def load_rag_resources(base_dir: Path | None = None):
    _, index_path, chunks_path = get_rag_paths(base_dir)

    model = get_embedding_model()

    if not index_path.exists() and not chunks_path.exists():
        index = faiss.IndexFlatIP(model.get_embedding_dimension())
        chunks = []
        return model, index, chunks

    index = load_vector_index(index_path)
    chunks = load_chunks(chunks_path)

    if index.ntotal != len(chunks):
        raise ValueError("FAISS index and chunk metadata do not match")

    if index.d != model.get_embedding_dimension():
        raise ValueError("Embedding dimensions do not match")

    return model, index, chunks


def add_document_to_index(
    pdf_path: str | Path,
    document_id: int,
    document_name: str,
    subject_id: int,
    subject_name: str,
    base_dir: Path | None = None,
) -> tuple[int, int]:
    """Extract PDF text, chunk with metadata, embed, and append to the shared FAISS index."""
    pages = extract_text_from_pdf(pdf_path)
    _, index_path, chunks_path = get_rag_paths(base_dir)

    with _index_lock:
        if index_path.exists() and chunks_path.exists():
            index = load_vector_index(index_path)
            existing_chunks = load_chunks(chunks_path)
        else:
            index = faiss.IndexFlatIP(EMBEDDING_DIMENSION)
            existing_chunks = []

        next_chunk_id = (
            max((c.get("chunk_id", 0) for c in existing_chunks), default=0) + 1
        )
        new_chunks = chunk_text(
            pages=pages,
            document_id=document_id,
            document_name=document_name,
            subject_id=subject_id,
            subject_name=subject_name,
            start_chunk_id=next_chunk_id,
        )
        if not new_chunks:
            raise ValueError("No text chunks could be created from this PDF")

        embeddings = generate_embeddings(new_chunks).astype("float32")
        index.add(embeddings)
        updated_chunks = existing_chunks + new_chunks

        save_vector_index(index, index_path)
        save_chunks(updated_chunks, chunks_path)

    return len(pages), len(new_chunks)


def remove_document_from_index(
    document_id: int,
    document_name: str | None = None,
    base_dir: Path | None = None,
) -> int:
    """Remove all chunks belonging to document_id and rebuild the FAISS index from remaining vectors."""
    _, index_path, chunks_path = get_rag_paths(base_dir)

    with _index_lock:
        if not index_path.exists() or not chunks_path.exists():
            return 0

        index = load_vector_index(index_path)
        existing_chunks = load_chunks(chunks_path)

        if index.ntotal != len(existing_chunks):
            raise ValueError("FAISS index and chunk metadata do not match")

        keep_indices = []
        remaining_chunks = []
        removed_count = 0

        for i, chunk in enumerate(existing_chunks):
            matches_id = chunk.get("document_id") == document_id
            matches_legacy_name = (
                chunk.get("document_id") is None
                and document_name is not None
                and chunk.get("document_name") == document_name
            )
            if matches_id or matches_legacy_name:
                removed_count += 1
            else:
                keep_indices.append(i)
                remaining_chunks.append(chunk)

        if removed_count == 0:
            return 0

        new_index = faiss.IndexFlatIP(index.d)
        if keep_indices:
            vectors = np.vstack([index.reconstruct(i) for i in keep_indices]).astype("float32")
            new_index.add(vectors)

        save_vector_index(new_index, index_path)
        save_chunks(remaining_chunks, chunks_path)

    return removed_count


def rebuild_faiss_index(
    materials_with_subjects: list[tuple[object, str]],
    storage,
    base_dir: Path | None = None,
) -> tuple[int, int]:
    """Rebuild FAISS index and chunk metadata atomically from persisted study materials."""
    _, index_path, chunks_path = get_rag_paths(base_dir)
    all_chunks: list[dict] = []
    next_chunk_id = 1
    processed_docs = 0

    for material, subject_name in materials_with_subjects:
        with storage.open_local_path(material.file_path) as local_pdf:
            pages = extract_text_from_pdf(local_pdf)
        doc_chunks = chunk_text(
            pages=pages,
            document_id=material.id,
            document_name=material.document_name,
            subject_id=material.subject_id,
            subject_name=subject_name,
            start_chunk_id=next_chunk_id,
        )
        all_chunks.extend(doc_chunks)
        next_chunk_id += len(doc_chunks)
        processed_docs += 1

    with _index_lock:
        if all_chunks:
            embeddings = generate_embeddings(all_chunks).astype("float32")
            new_index = build_vector_index(embeddings)
        else:
            new_index = faiss.IndexFlatIP(EMBEDDING_DIMENSION)

        save_vector_index(new_index, index_path)
        save_chunks(all_chunks, chunks_path)

    return processed_docs, len(all_chunks)


def retrieve_context(
    question: str,
    model,
    index,
    chunks: list[dict],
    top_k: int = 3,
    subject_id: int | None = None,
    allowed_document_ids: set[int] | None = None,
) -> list[dict]:
    if not question.strip():
        raise ValueError("Question cannot be empty")

    return search_chunks(
        query=question,
        model=model,
        index=index,
        chunks=chunks,
        top_k=top_k,
        subject_id=subject_id,
        allowed_document_ids=allowed_document_ids,
    )


def build_context(retrieved_chunks: list[dict]) -> str:
    if not retrieved_chunks:
        return "No relevant information found in the study materials."

    context_parts = []
    for chunk in retrieved_chunks:
        doc_label = chunk.get("document_name") or "Uploaded Study Material"
        context = (
            f"Document: {doc_label}\n"
            f"Source page: {chunk['page_number']}\n"
            f"Relevance score: {chunk['similarity_score']:.4f}\n"
            f"Content:\n{chunk['text']}"
        )
        context_parts.append(context)

    return "\n\n".join(context_parts)


def generate_answer(question: str, context: str = "") -> str:
    if not question.strip():
        raise ValueError("Question cannot be empty.")

    prompt = f"""
You are CampusPilot AI, an academic exam preparation assistant.

Answer the student's question using only the supplied study material.

STRICT RULES:

1. Answer exactly what the student asks. Stay within the scope
   of the question.
2. Use only facts supported by the supplied study material.
3. Never invent facts, explanations, formulas, variables,
   numerical values, or examples.
4. Do not include related concepts unless they are necessary
   to answer the question.
5. Do not include formulas unless the student asks for one
   or the formula is essential to the explanation.
6. Never introduce numerical constants from outside the material.
7. Never rearrange, modify, or guess a source formula.
8. If the material does not contain the requested information,
   clearly state that.
9. Explain in simple language suitable for engineering students.
10. Keep answers concise and exam-oriented.
11. Do not repeat background information unnecessarily.
12. Do not add a conclusion that repeats the answer.
13. When citing sources, cite only the Document name and Source page
    provided in the supplied study material.

ANSWER FORMAT:

- Begin with a direct answer.
- Explain only the relevant concept.
- Include a formula only when required.
- Define symbols only when a formula is included.
- Use short paragraphs or bullet points when appropriate.
- Do not force unnecessary sections into the answer.

STUDY MATERIAL:
{context}

STUDENT QUESTION:
{question}

Write the answer now.
"""

    return chat_completion(prompt, timeout=120)
