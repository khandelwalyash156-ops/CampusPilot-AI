"""Backend tests for Study Materials upload, duplicate prevention, RAG indexing, retrieval, and removal."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import backend.api.materials as materials_api
from backend.database import Base
from backend.dependencies.auth import verify_student_ownership
from backend.main import app
from backend.models import Student, StudyMaterial, Subject
from backend.rag import build_context, load_rag_resources, retrieve_context


def make_pdf_bytes(pages_text: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages_text:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


class StudyMaterialsTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root_dir = Path(self.tmpdir.name)
        self.db_path = self.root_dir / "test_materials.db"
        self.engine = create_engine(
            f"sqlite:///{self.db_path.as_posix()}",
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(self.engine, "connect")
        def _fk(dbapi_conn, _rec):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[materials_api.get_db] = override_get_db
        app.dependency_overrides[verify_student_ownership] = lambda: None
        self.base_dir_patch = patch.object(materials_api, "BASE_DIR", self.root_dir)
        self.base_dir_patch.start()
        self.client = TestClient(app)

        db = self.SessionLocal()
        try:
            student = Student(
                id=4,
                name="Yash",
                university="Jain University",
                course="CSE SE",
                semester=1,
            )
            db.add(student)
            db.flush()

            mac = Subject(
                name="Matrix Algebra and Calculus",
                subject_code="MAC",
                credits=1,
                priority=8,
                student_id=4,
            )
            ap = Subject(
                name="Applied Physics",
                subject_code="AP",
                credits=1,
                priority=8,
                student_id=4,
            )
            db.add_all([mac, ap])
            db.commit()
            self.mac_id = mac.id
            self.ap_id = ap.id
        finally:
            db.close()

    def tearDown(self):
        self.base_dir_patch.stop()
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.tmpdir.cleanup()

    def test_upload_duplicate_retrieval_and_delete(self):
        pdf_bytes = make_pdf_bytes([
            "Eigenvalues and eigenvectors satisfy A v = lambda v in linear algebra.",
            "Cayley Hamilton theorem states every square matrix satisfies its characteristic equation.",
        ])

        res = self.client.post(
            "/students/4/materials/upload",
            data={"subject_id": str(self.mac_id)},
            files={"file": ("linear_algebra_notes.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(res.status_code, 200)
        uploaded = res.json()
        self.assertEqual(uploaded["status"], "indexed")
        self.assertEqual(uploaded["page_count"], 2)
        self.assertEqual(uploaded["chunk_count"], 2)
        self.assertEqual(uploaded["subject_name"], "Matrix Algebra and Calculus")
        self.assertTrue((self.root_dir / uploaded["file_path"]).exists())

        # Duplicate upload with a different filename must be rejected (409)
        dup_res = self.client.post(
            "/students/4/materials/upload",
            data={"subject_id": str(self.mac_id)},
            files={"file": ("renamed_copy.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(dup_res.status_code, 409)

        # Retrieval must cite document name and page number
        model, index, chunks = load_rag_resources(base_dir=self.root_dir)
        self.assertEqual(index.ntotal, 2)
        results = retrieve_context(
            "What does Cayley Hamilton theorem state?",
            model=model,
            index=index,
            chunks=chunks,
            top_k=2,
        )
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["document_name"], "linear_algebra_notes.pdf")
        self.assertEqual(results[0]["page_number"], 2)
        context = build_context(results)
        self.assertIn("Document: linear_algebra_notes.pdf", context)
        self.assertIn("Source page: 2", context)

        # Upload a second PDF under Applied Physics
        ap_pdf = make_pdf_bytes(["Fermi energy is the highest occupied quantum state at zero kelvin."])
        res2 = self.client.post(
            "/students/4/materials/upload",
            data={"subject_id": str(self.ap_id)},
            files={"file": ("semiconductors.pdf", ap_pdf, "application/pdf")},
        )
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.json()["status"], "indexed")

        # Delete first document -> only its 2 chunks are removed; second doc's 1 chunk stays
        del_res = self.client.delete(f"/students/4/materials/{uploaded['id']}")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(del_res.json()["removed_chunks"], 2)
        self.assertFalse((self.root_dir / uploaded["file_path"]).exists())

        _, index_after, chunks_after = load_rag_resources(base_dir=self.root_dir)
        self.assertEqual(index_after.ntotal, 1)
        self.assertEqual(len(chunks_after), 1)
        self.assertEqual(chunks_after[0]["document_name"], "semiconductors.pdf")

    def test_empty_text_pdf_marks_failed_with_error_message(self):
        blank_pdf = make_pdf_bytes([""])
        res = self.client.post(
            "/students/4/materials/upload",
            data={"subject_id": str(self.ap_id)},
            files={"file": ("scanned_blank.pdf", blank_pdf, "application/pdf")},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "failed")
        self.assertIn("No extractable text", body["error_message"])
        self.assertFalse((self.root_dir / body["file_path"]).exists())


if __name__ == "__main__":
    unittest.main()
