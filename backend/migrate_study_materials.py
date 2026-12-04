"""Transactional, idempotent migration for study_materials and backfill of existing Physics PDF."""

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pymupdf

from backend.database import BASE_DIR, DATABASE_PATH
from backend.rag import get_rag_paths, load_chunks, save_chunks


def migrate(db_path: Path = DATABASE_PATH, root_dir: Path = BASE_DIR) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS study_materials (
                id INTEGER NOT NULL PRIMARY KEY,
                student_id INTEGER NOT NULL REFERENCES students (id),
                subject_id INTEGER NOT NULL REFERENCES subjects (id),
                document_name VARCHAR NOT NULL,
                file_path VARCHAR NOT NULL,
                file_hash VARCHAR NOT NULL,
                file_size INTEGER NOT NULL,
                page_count INTEGER NOT NULL DEFAULT 0,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                status VARCHAR NOT NULL DEFAULT 'processing',
                error_message VARCHAR,
                uploaded_at VARCHAR NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_study_material_student_hash
            ON study_materials (student_id, file_hash)
            """
        )

        # Backfill existing Physics PDF if present for student_id=4 and subject_id=8 (Applied Physics)
        docs_dir, _, chunks_path = get_rag_paths(root_dir)
        legacy_pdf = docs_dir / "UNIT-5 Conductors and Semiconductors.pdf.pdf"
        student_exists = cursor.execute(
            "SELECT 1 FROM students WHERE id = 4"
        ).fetchone()
        subject_row = cursor.execute(
            "SELECT id, name FROM subjects WHERE id = 8 AND student_id = 4"
        ).fetchone()

        if legacy_pdf.exists() and student_exists and subject_row:
            pdf_bytes = legacy_pdf.read_bytes()
            file_hash = hashlib.sha256(pdf_bytes).hexdigest()
            existing = cursor.execute(
                "SELECT id FROM study_materials WHERE student_id = 4 AND file_hash = ?",
                (file_hash,),
            ).fetchone()

            chunks = load_chunks(chunks_path) if chunks_path.exists() else []
            if existing is None:
                with pymupdf.open(legacy_pdf) as doc:
                    page_count = len(doc)
                uploaded_at = datetime.fromtimestamp(
                    legacy_pdf.stat().st_mtime, tz=timezone.utc
                ).isoformat()
                rel_path = legacy_pdf.relative_to(root_dir).as_posix()
                cursor.execute(
                    """
                    INSERT INTO study_materials (
                        student_id, subject_id, document_name, file_path, file_hash,
                        file_size, page_count, chunk_count, status, error_message, uploaded_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        4,
                        subject_row[0],
                        legacy_pdf.name,
                        rel_path,
                        file_hash,
                        len(pdf_bytes),
                        page_count,
                        len(chunks),
                        "indexed",
                        None,
                        uploaded_at,
                    ),
                )
                doc_id = cursor.lastrowid
            else:
                doc_id = existing[0]

            # Enrich existing chunks with document/subject metadata if missing
            if chunks:
                modified = False
                for chunk in chunks:
                    if chunk.get("document_id") is None:
                        chunk["document_id"] = doc_id
                        chunk["document_name"] = legacy_pdf.name
                        chunk["subject_id"] = subject_row[0]
                        chunk["subject_name"] = subject_row[1]
                        modified = True
                if modified:
                    save_chunks(chunks, chunks_path)

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate()
    print("Study materials migration completed successfully.")
