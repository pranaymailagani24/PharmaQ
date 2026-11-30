import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from docx import Document
from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings

from app.ingestion.document_loader import load_document
from app.ingestion.text_splitter import split_pages
from app.main import app


class PharmaQTests(unittest.TestCase):
    def setUp(self):
        from app.llm import local_llm
        local_llm._active_model = local_llm.PRIMARY_LLM_MODEL
        local_llm._fallback_reason = None

    @staticmethod
    def clean_testdata(folder):
        if folder.exists():
            for child in folder.iterdir():
                if child.is_file():
                    child.unlink()
                elif child.is_dir():
                    PharmaQTests.clean_testdata(child)
                    child.rmdir()
            folder.rmdir()

    def test_pdf_loader_preserves_page_numbers(self):
        from pypdf import PdfWriter
        folder = Path(__file__).parent / ".testdata"
        folder.mkdir(exist_ok=True)
        path = folder / "blank.pdf"
        try:
            writer = PdfWriter()
            writer.add_blank_page(width=72, height=72)
            with path.open("wb") as output:
                writer.write(output)
            self.assertEqual(load_document(path), [(1, "")])
        finally:
            path.unlink(missing_ok=True)

    def test_splitter_preserves_pdf_page(self):
        chunks = split_pages([(3, "A quality procedure describes controlled review. " * 40)], "doc-1", "quality.pdf")
        self.assertTrue(chunks)
        self.assertTrue(all(meta["reference"] == 3 and meta["reference_type"] == "page" for _, meta in chunks))

    def test_docx_loader_uses_paragraph_reference(self):
        folder = Path(__file__).parent / ".testdata"
        folder.mkdir(exist_ok=True)
        path = folder / "quality.docx"
        try:
            doc = Document()
            doc.add_paragraph("Scope")
            doc.add_paragraph("The quality unit reviews each deviation.")
            doc.save(path)
            self.assertEqual(load_document(path), [(1, "Scope"), (2, "The quality unit reviews each deviation.")])
        finally:
            path.unlink(missing_ok=True)

    def test_empty_docx_has_no_extractable_chunks(self):
        folder = Path(__file__).parent / ".testdata"
        folder.mkdir(exist_ok=True)
        path = folder / "empty.docx"
        try:
            Document().save(path)
            self.assertEqual(split_pages(load_document(path), "d", path.name), [])
        finally:
            path.unlink(missing_ok=True)

    def test_health_endpoint_reports_backend(self):
        with patch("app.api.routes.ollama_status", return_value={"available": False, "models": [], "primary_llm_available": False, "fallback_llm_available": False, "embedding_available": False}):
            response = TestClient(app).get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["ollama"]["available"])

    def test_chat_reports_missing_ollama(self):
        with patch("app.api.routes.ollama_status", return_value={"available": False, "models": [], "primary_llm_available": False, "fallback_llm_available": False, "embedding_available": False}):
            response = TestClient(app).post("/chat", json={"question": "What is the procedure?"})
        self.assertEqual(response.status_code, 503)
        self.assertIn("Ollama is unavailable", response.json()["detail"])

    def test_chat_reports_both_llms_missing(self):
        with patch("app.api.routes.ollama_status", return_value={"available": True, "models": [], "primary_llm_available": False, "fallback_llm_available": False, "embedding_available": True}):
            response = TestClient(app).post("/chat", json={"question": "What is the procedure?"})
        self.assertEqual(response.status_code, 503)
        self.assertIn("Both configured LLM models are unavailable", response.json()["detail"])

    def test_chat_reports_missing_fixed_embedding_model(self):
        from app.config import PRIMARY_LLM_MODEL
        with patch("app.api.routes.ollama_status", return_value={"available": True, "models": [PRIMARY_LLM_MODEL], "primary_llm_available": True, "fallback_llm_available": False, "embedding_available": False}):
            response = TestClient(app).post("/chat", json={"question": "What is the procedure?"})
        self.assertEqual(response.status_code, 503)
        self.assertIn("Embedding model nomic-embed-text is unavailable", response.json()["detail"])

    def test_primary_is_preferred_when_both_llms_are_installed(self):
        from app.config import FALLBACK_LLM_MODEL, PRIMARY_LLM_MODEL
        from app.llm.local_llm import runtime_status
        result = runtime_status([PRIMARY_LLM_MODEL, FALLBACK_LLM_MODEL])
        self.assertEqual(result["active_llm_model"], PRIMARY_LLM_MODEL)
        self.assertFalse(result["fallback_active"])

    def test_answer_context_uses_one_resource_and_short_citation(self):
        from langchain_core.documents import Document
        from app.api.routes import single_resource_context
        first = Document(page_content="Best matching passage. " * 20, metadata={"document_id": "doc-a", "filename": "procedure.pdf", "reference_type": "page", "reference": 4})
        second = Document(page_content="Supporting passage from the same document.", metadata={"document_id": "doc-a", "filename": "procedure.pdf", "reference_type": "page", "reference": 4})
        other = Document(page_content="Another document must not enter the selected context.", metadata={"document_id": "doc-b", "filename": "other.pdf", "reference_type": "page", "reference": 2})
        context, sources, used = single_resource_context([(first, 0.1), (other, 0.15), (second, 0.2)])
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["filename"], "procedure.pdf")
        self.assertEqual(sources[0]["location"], "page 4")
        self.assertLessEqual(len(sources[0]["excerpt"]), 180)
        self.assertIn("Supporting passage", context)
        self.assertNotIn("Another document", context)
        self.assertEqual(used, 2)

    def test_health_reports_explicit_fallback_model(self):
        from app.config import FALLBACK_LLM_MODEL, EMBED_MODEL
        with patch("app.api.routes.ollama_status", return_value={"available": True, "models": [FALLBACK_LLM_MODEL, EMBED_MODEL], "primary_llm_available": False, "fallback_llm_available": True, "embedding_available": True}):
            result = TestClient(app).get("/health").json()
        self.assertEqual(result["models"]["active_llm"], FALLBACK_LLM_MODEL)
        self.assertTrue(result["fallback_active"])
        self.assertIn("not installed", result["fallback_reason"])

    def test_model_constants_are_exactly_configured_local_models(self):
        from app.config import EMBED_MODEL, FALLBACK_LLM_MODEL, PRIMARY_LLM_MODEL
        self.assertEqual(PRIMARY_LLM_MODEL, "qwen2.5:7b")
        self.assertEqual(FALLBACK_LLM_MODEL, "qwen2.5:3b")
        self.assertEqual(EMBED_MODEL, "nomic-embed-text")

    def test_fallback_when_primary_is_not_installed_is_visible(self):
        from app.config import FALLBACK_LLM_MODEL
        from app.llm import local_llm
        with patch.object(local_llm, "ChatOllama") as client:
            client.return_value.invoke.return_value.content = "fallback response"
            result = local_llm.answer("question", "context", installed_models=[FALLBACK_LLM_MODEL])
        self.assertEqual(result, "fallback response")
        client.assert_called_once()
        self.assertEqual(client.call_args.kwargs["model"], FALLBACK_LLM_MODEL)
        self.assertEqual(client.call_args.kwargs["num_predict"], 160)
        self.assertTrue(local_llm.runtime_status([FALLBACK_LLM_MODEL])["fallback_active"])

    def test_resource_initialization_failure_activates_fallback(self):
        from app.config import FALLBACK_LLM_MODEL, PRIMARY_LLM_MODEL
        from app.llm import local_llm
        primary_client, fallback_client = Mock(), Mock()
        primary_client.invoke.side_effect = RuntimeError("model requires more system memory than is available")
        fallback_client.invoke.return_value.content = "fallback response"
        with patch.object(local_llm, "ChatOllama", side_effect=[primary_client, fallback_client]) as client:
            result = local_llm.answer("question", "context", installed_models=[PRIMARY_LLM_MODEL, FALLBACK_LLM_MODEL])
        self.assertEqual(result, "fallback response")
        self.assertEqual([call.kwargs["model"] for call in client.call_args_list], [PRIMARY_LLM_MODEL, FALLBACK_LLM_MODEL])
        status = local_llm.runtime_status([PRIMARY_LLM_MODEL, FALLBACK_LLM_MODEL])
        self.assertEqual(status["active_llm_model"], FALLBACK_LLM_MODEL)
        self.assertTrue(status["fallback_active"])
        self.assertIn("resource error", status["fallback_reason"])

    def test_unrelated_primary_error_does_not_switch_models(self):
        from app.config import FALLBACK_LLM_MODEL, PRIMARY_LLM_MODEL
        from app.llm import local_llm
        with patch.object(local_llm, "ChatOllama") as client:
            client.return_value.invoke.side_effect = RuntimeError("request canceled")
            with self.assertRaisesRegex(RuntimeError, "request canceled"):
                local_llm.answer("question", "context", installed_models=[PRIMARY_LLM_MODEL, FALLBACK_LLM_MODEL])
        client.assert_called_once()
        self.assertEqual(local_llm.runtime_status([PRIMARY_LLM_MODEL, FALLBACK_LLM_MODEL])["active_llm_model"], PRIMARY_LLM_MODEL)

    def test_non_resource_initialization_error_does_not_switch_models(self):
        from app.config import FALLBACK_LLM_MODEL, PRIMARY_LLM_MODEL
        from app.llm import local_llm
        with patch.object(local_llm, "ChatOllama") as client:
            client.return_value.invoke.side_effect = RuntimeError("failed to load model configuration")
            with self.assertRaisesRegex(RuntimeError, "failed to load model configuration"):
                local_llm.answer("question", "context", installed_models=[PRIMARY_LLM_MODEL, FALLBACK_LLM_MODEL])
        client.assert_called_once()

    def test_chat_sessions_persist_and_can_be_reopened(self):
        from app.api import routes
        folder = Path(__file__).parent / ".testdata"
        folder.mkdir(exist_ok=True)
        sessions_path = folder / "chats.json"
        activity_path = folder / "activity.json"
        with patch.object(routes, "CHATS_FILE", sessions_path), \
             patch.object(routes, "ACTIVITY_FILE", activity_path), \
             patch.object(routes, "ollama_status", return_value={"available": True, "models": ["qwen2.5:7b", "nomic-embed-text"], "primary_llm_available": True, "fallback_llm_available": False, "embedding_available": True}), \
             patch.object(routes, "search", return_value=[]), \
             patch.object(routes, "docs_read", return_value=[]), \
             patch.object(routes, "docs_write"):
            try:
                client = TestClient(app)
                first = client.post("/chat", json={"question": "What does the quality policy say?"})
                chat_id = first.json()["session_id"]
                second = client.post("/chat", json={"question": "Can you summarize that?", "session_id": chat_id})
                self.assertEqual(second.status_code, 200)
                listed = client.get("/chats")
                self.assertEqual(len(listed.json()), 1)
                self.assertEqual(listed.json()[0]["message_count"], 4)
                reopened = client.get(f"/chats/{chat_id}")
                self.assertEqual(reopened.json()["messages"][0]["content"], "What does the quality policy say?")
                self.assertEqual(reopened.json()["messages"][-2]["content"], "Can you summarize that?")
            finally:
                sessions_path.unlink(missing_ok=True)
                activity_path.unlink(missing_ok=True)

    def test_embedding_service_uses_configured_local_model(self):
        from app.embeddings.embedding_service import embeddings
        obj = embeddings()
        self.assertEqual(obj.model, "nomic-embed-text")
        self.assertEqual(obj.base_url, "http://localhost:11434")

    def test_faiss_persistence_retrieval_and_rebuild(self):
        from app.retrieval import vector_store

        class FakeEmbeddings(Embeddings):
            def embed_documents(self, texts):
                return [[float(len(text)), 1.0] for text in texts]
            def embed_query(self, text):
                return [float(len(text)), 1.0]

        folder = Path(__file__).parent / ".testdata" / "faiss"
        folder.mkdir(parents=True, exist_ok=True)
        with patch.object(vector_store, "INDEX_DIR", folder), patch.object(vector_store, "embeddings", FakeEmbeddings):
            try:
                vector_store.add_chunks([("procedure text", {"document_id": "one", "filename": "a.pdf", "reference": 1})])
                self.assertEqual(vector_store.chunk_count(), 1)
                self.assertEqual(vector_store.search("procedure", 1)[0][0].metadata["document_id"], "one")
                vector_store.rebuild([])
                self.assertEqual(vector_store.chunk_count(), 0)
            finally:
                self.clean_testdata(folder)

    def test_document_deletion_removes_metadata_and_source_file(self):
        from app.api import routes
        folder = Path(__file__).parent / ".testdata"
        folder.mkdir(exist_ok=True)
        stored = folder / "doc.docx"
        stored.write_bytes(b"placeholder")
        docs = [{"id": "remove-me", "filename": "doc.docx", "storage_name": stored.name}]
        with patch.object(routes, "UPLOAD_DIR", folder), patch.object(routes, "docs_read", return_value=docs), patch.object(routes, "docs_write") as write, patch.object(routes, "rebuild") as rebuild:
            result = routes.delete_document("remove-me")
        self.assertEqual(result["deleted"], "remove-me")
        self.assertEqual(write.call_args.args[0], [])
        rebuild.assert_called_once_with([])
        self.assertFalse(stored.exists())


if __name__ == "__main__":
    unittest.main()
