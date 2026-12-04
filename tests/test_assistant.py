"""Backend tests for the AI Study Assistant endpoint, RAG retrieval, citations, and error handling."""

import unittest
from unittest.mock import patch

import requests
from fastapi.testclient import TestClient

from backend.dependencies.auth import verify_student_ownership
from backend.main import app


class AssistantTests(unittest.TestCase):
    def setUp(self):
        app.dependency_overrides[verify_student_ownership] = lambda: None
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_physics_pdf_retrieval_and_structured_citations(self):
        with patch("backend.api.assistant.generate_answer") as mock_gen:
            mock_gen.return_value = "Fermi energy is the highest occupied energy level at 0 K."

            res = self.client.post(
                "/students/4/assistant/ask",
                json={"question": "What is Fermi energy?", "subject_id": 8},
            )

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["grounded"])
        self.assertIn("Fermi energy", body["answer"])
        self.assertGreaterEqual(len(body["sources"]), 1)

        first_source = body["sources"][0]
        self.assertEqual(
            first_source["document_name"],
            "UNIT-5 Conductors and Semiconductors.pdf.pdf",
        )
        self.assertEqual(first_source["subject_name"], "Applied Physics")
        self.assertIsInstance(first_source["page_number"], int)
        self.assertGreaterEqual(first_source["page_number"], 1)

        # Verify context passed to generate_answer includes document name and page number
        _, passed_context = mock_gen.call_args[0]
        self.assertIn("Document: UNIT-5 Conductors and Semiconductors.pdf.pdf", passed_context)
        self.assertIn("Source page:", passed_context)

    def test_subject_filter_without_materials_returns_ungrounded_message(self):
        with patch("backend.api.assistant.generate_answer") as mock_gen:
            res = self.client.post(
                "/students/4/assistant/ask",
                json={"question": "What is an eigenvalue?", "subject_id": 3},
            )
            mock_gen.assert_not_called()

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertFalse(body["grounded"])
        self.assertEqual(body["sources"], [])
        self.assertIn("Matrix Algebra and Calculus", body["answer"])

    def test_ollama_connection_error_is_sanitized(self):
        with patch(
            "backend.api.assistant.generate_answer",
            side_effect=requests.exceptions.ConnectionError("http://localhost:11434 refused"),
        ):
            res = self.client.post(
                "/students/4/assistant/ask",
                json={"question": "Explain drift velocity."},
            )

        self.assertEqual(res.status_code, 503)
        detail = res.json()["detail"]
        self.assertNotIn("11434", detail)
        self.assertNotIn("localhost", detail)

    def test_ollama_timeout_returns_504(self):
        with patch(
            "backend.api.assistant.generate_answer",
            side_effect=requests.exceptions.Timeout("timed out"),
        ):
            res = self.client.post(
                "/students/4/assistant/ask",
                json={"question": "Explain drift velocity."},
            )

        self.assertEqual(res.status_code, 504)

    def test_validation_and_missing_entities(self):
        empty_q = self.client.post(
            "/students/4/assistant/ask",
            json={"question": "   "},
        )
        self.assertEqual(empty_q.status_code, 422)

        bad_student = self.client.post(
            "/students/99999/assistant/ask",
            json={"question": "What is drift velocity?"},
        )
        self.assertEqual(bad_student.status_code, 404)

        bad_subject = self.client.post(
            "/students/4/assistant/ask",
            json={"question": "What is drift velocity?", "subject_id": 99999},
        )
        self.assertEqual(bad_subject.status_code, 404)

    def test_unsupported_off_topic_question_returns_empty_sources(self):
        with patch("backend.api.assistant.generate_answer") as mock_gen:
            res = self.client.post(
                "/students/4/assistant/ask",
                json={"question": "What caused the French Revolution?"},
            )
            mock_gen.assert_not_called()

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertFalse(body["grounded"])
        self.assertEqual(body["sources"], [])

    def test_llm_refusal_clears_sources_even_when_chunks_pass_threshold(self):
        with patch("backend.api.assistant.generate_answer") as mock_gen:
            mock_gen.return_value = (
                "The supplied study material does not contain information about quantum gravity."
            )
            res = self.client.post(
                "/students/4/assistant/ask",
                json={"question": "What is Fermi energy in quantum gravity?", "subject_id": 8},
            )

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertFalse(body["grounded"])
        self.assertEqual(body["sources"], [])
        self.assertIn("does not contain", body["answer"])

    def test_supported_hall_effect_question_preserves_citations(self):
        with patch("backend.api.assistant.generate_answer") as mock_gen:
            mock_gen.return_value = "The Hall effect produces a transverse voltage in a conductor."
            res = self.client.post(
                "/students/4/assistant/ask",
                json={"question": "What is the Hall effect?", "subject_id": 8},
            )

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["grounded"])
        self.assertGreaterEqual(len(body["sources"]), 1)
        self.assertEqual(
            body["sources"][0]["document_name"],
            "UNIT-5 Conductors and Semiconductors.pdf.pdf",
        )


if __name__ == "__main__":
    unittest.main()
