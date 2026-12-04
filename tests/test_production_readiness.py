"""Production-readiness tests for LLM adapter, S3/local storage, FAISS rebuild, PostgreSQL DDL, rate limiting, and health."""

import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from backend.database import Base
from backend.main import app
from backend.rag import load_rag_resources, rebuild_faiss_index
from backend.services.llm import chat_completion, get_llm_config
from backend.services.rate_limit import rate_limiter
from backend.services.storage import LocalStorageBackend, S3StorageBackend


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


class ProductionReadinessTests(unittest.TestCase):
    def tearDown(self):
        rate_limiter.reset()

    def test_llm_adapter_ollama_default_and_openai_compatible(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CAMPUSPILOT_LLM_PROVIDER", None)
            cfg = get_llm_config()
            self.assertEqual(cfg["provider"], "ollama")
            self.assertEqual(cfg["model"], "qwen2.5:3b-instruct")

        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "Hosted answer"}}]
        }
        mock_resp.raise_for_status.return_value = None

        with patch.dict(
            os.environ,
            {
                "CAMPUSPILOT_LLM_PROVIDER": "openai_compatible",
                "CAMPUSPILOT_LLM_BASE_URL": "https://api.example.com/v1",
                "CAMPUSPILOT_LLM_MODEL": "qwen2.5-7b-instruct",
                "CAMPUSPILOT_LLM_API_KEY": "test-secret-key",
            },
        ), patch("backend.services.llm.requests.post", return_value=mock_resp) as mock_post:
            answer = chat_completion("Explain Fermi energy")

        self.assertEqual(answer, "Hosted answer")
        call_args, call_kwargs = mock_post.call_args
        self.assertEqual(call_args[0], "https://api.example.com/v1/chat/completions")
        self.assertEqual(call_kwargs["headers"]["Authorization"], "Bearer test-secret-key")
        self.assertEqual(call_kwargs["json"]["model"], "qwen2.5-7b-instruct")

    def test_local_and_s3_storage_and_faiss_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = LocalStorageBackend(root_dir=root)
            pdf_bytes = _make_pdf_bytes("Semiconductor band gap and Fermi level.")
            key = local.save_bytes("knowledge_base/documents/test.pdf", pdf_bytes)
            self.assertTrue(local.exists(key))
            self.assertEqual(local.read_bytes(key), pdf_bytes)

            with self.assertRaises(ValueError):
                local.save_bytes("../escape.pdf", pdf_bytes)

            # Rebuild FAISS from stored PDF
            fake_mat = SimpleNamespace(
                id=101,
                document_name="test.pdf",
                subject_id=8,
                file_path=key,
            )
            docs, chunks_count = rebuild_faiss_index(
                [(fake_mat, "Applied Physics")],
                storage=local,
                base_dir=root,
            )
            self.assertEqual(docs, 1)
            self.assertEqual(chunks_count, 1)

            _, idx, chunks = load_rag_resources(base_dir=root)
            self.assertEqual(idx.ntotal, 1)
            self.assertEqual(chunks[0]["document_id"], 101)

            local.delete(key)
            self.assertFalse(local.exists(key))

        # S3 / Cloudflare R2 backend with mocked boto3 client
        mock_client = MagicMock()
        mock_client.get_object.return_value = {"Body": BytesIO(b"%PDF-1.4 sample")}
        s3 = S3StorageBackend(bucket="campuspilot-pdfs", client=mock_client)
        saved_key = s3.save_bytes("students/4/AP/notes.pdf", b"%PDF-1.4 sample")
        self.assertEqual(saved_key, "students/4/AP/notes.pdf")
        mock_client.put_object.assert_called_once()
        with s3.open_local_path(saved_key) as tmp_pdf:
            self.assertTrue(tmp_pdf.exists())
            self.assertEqual(tmp_pdf.read_bytes(), b"%PDF-1.4 sample")
        self.assertFalse(tmp_pdf.exists())
        s3.delete(saved_key)
        mock_client.delete_object.assert_called_once()

    def test_postgresql_dialect_ddl_compiles_cleanly(self):
        pg = postgresql.dialect()
        compiled_tables = []
        for table in Base.metadata.sorted_tables:
            ddl = str(CreateTable(table).compile(dialect=pg))
            self.assertIn(table.name, ddl)
            compiled_tables.append(table.name)
            for idx in table.indexes:
                idx_ddl = str(CreateIndex(idx).compile(dialect=pg))
                self.assertIn(idx.name, idx_ddl)
        self.assertIn("students", compiled_tables)
        self.assertIn("student_sessions", compiled_tables)
        self.assertIn("study_materials", compiled_tables)

    def test_health_endpoint_and_rate_limiter(self):
        client = TestClient(app)
        res = client.get("/health")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "healthy")
        self.assertEqual(body["database"], "ok")
        self.assertIn("llm_provider", body)

        rate_limiter.reset()
        for _ in range(10):
            client.post("/auth/login", json={"email": "nobody@example.com", "password": "wrongpassword"})
        limited = client.post("/auth/login", json={"email": "nobody@example.com", "password": "wrongpassword"})
        self.assertEqual(limited.status_code, 429)


if __name__ == "__main__":
    unittest.main()
