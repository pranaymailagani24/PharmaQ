# PharmaQ — Offline AI Knowledge & Quality Assistant

PharmaQ is a local document search and question answering workspace for pharmaceutical quality and manufacturing teams. It indexes PDF and DOCX files on the machine and uses Ollama for embeddings and answer generation. It is an assignment prototype, not a validated GxP system.

## Problem and features

PharmaQ makes internal SOP, GMP, QMS, deviation, CAPA, manufacturing, and QC documents searchable through a focused AI Assistant workspace. Users upload documents and chat from the same screen. Each completed conversation is saved locally and appears in the left chat list; a new app launch opens a fresh chat. Overview keeps the uploaded document list and saved conversations together. System Settings exposes local model status and retrieval preferences. Answers include cited excerpts with page or paragraph references; the interface avoids reporting unmeasured retrieval quality scores.

## Technology and model choices

- React, TypeScript, Vite, Tailwind CSS, React Router, Axios, and Lucide React.
- FastAPI, Pydantic, Uvicorn, LangChain, LangChain Ollama, FAISS CPU, PyPDF, and python-docx.
- `qwen2.5:7b` remains the primary answer model. `qwen2.5:3b` is used only if 7B is not installed or cannot initialize because of a model/resource error. PharmaQ displays a visible notice whenever 3B is active. `nomic-embed-text` remains the only embedding model regardless of which Qwen model is active. These local models were selected to support offline use and document privacy, not to claim greater capability than hosted models.

## Architecture

React calls the local FastAPI service. The backend extracts and splits documents at 800 characters with 150-character overlap, obtains embeddings from local `nomic-embed-text`, and saves a FAISS index plus local metadata and source files. At question time it embeds the question, retrieves up to five candidate chunks, and asks `qwen2.5:7b` to answer from up to two chunks from the strongest matching document. Answers stream into the chat as tokens arrive. The only LLM fallback is `qwen2.5:3b`, and the interface/API report when it is active. There are no external model fallbacks.

For faster concise responses, generation is capped at 72 tokens, uses a 1024-token context window, keeps local models warm for ten minutes, and sends only the most recent short history turn. The answer context is limited to the two highest-ranked chunks from its strongest source document, and the UI shows one citation resource with a short excerpt and page/paragraph references. These are latency settings, not evidence of improved answer accuracy; tune retrieval against a labeled, reviewed benchmark before making accuracy claims.

## Structure

`app/` contains API, ingestion, local embedding/LLM, retrieval, and configuration modules. `frontend/` contains the React/Vite interface and API client. `tests/` contains backend unit tests. Uploaded files, metadata, and the index are stored under `data/` by default and excluded from git.

## Setup on Windows

Python dependencies are listed in `requirements.txt`. Create a local `.venv` and install them with:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Install frontend dependencies once:

```powershell
cd frontend
npm install
cd ..
```

### Ollama models

Install Ollama and download the models before disconnecting from the internet:

```powershell
ollama pull qwen2.5:7b
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
ollama serve
```

The required models are `qwen2.5:7b`, `qwen2.5:3b`, and `nomic-embed-text`. PharmaQ never downloads models at startup. Keep Ollama running. The API reports a missing Ollama service, missing embedding model, or missing pair of LLMs explicitly. Model downloads are setup-only; normal indexing and chat are local. If 7B cannot initialize for a detected resource/model error, 3B is selected and a visible fallback notice is shown.

## Run

After completing the setup above, open two PowerShell terminals in the PharmaQ project folder. Start the backend in the first terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The API and interactive docs are at `http://127.0.0.1:8000` and `http://127.0.0.1:8000/docs`.

Start the frontend in the second terminal:

```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173`. Keep both terminals open while using the app. The backend command must run from the project root; run `npm run dev` from `frontend/`.

## Repository hygiene

`.gitignore` excludes local Python and Node environments, uploaded documents, the FAISS index, and local metadata. These files stay on the developer's device and should not be committed. `.editorconfig` keeps indentation and line endings consistent, and `.vscode/settings.json` hides generated or private local data from the editor's file tree and search.

## Use

Upload PDF or DOCX files from AI Assistant. PDFs retain page numbers; DOCX citations use paragraph references because reliable page layout is unavailable from the parser. Ask questions in AI Assistant and inspect the cited source before using an answer. Deleting a file moves it to the Recycle Bin and rebuilds FAISS without it; restoring it rebuilds the index to include it again. Duplicate file content, unsupported types, empty/unextractable content, and files over 25 MB are rejected.

## API

- `GET /health`, `GET /stats`
- `GET /documents`, `GET /documents/{document_id}`, `POST /documents/upload`, `DELETE /documents/{document_id}`, `POST /documents/{document_id}/restore`
- `POST /chat`, `POST /chat/stream`
- `GET /chats`, `GET /chats/{chat_id}`, `DELETE /chats/{chat_id}`, `POST /chats/{chat_id}/restore`, `GET /trash`
- `GET /evaluation`
- `GET /settings`, `PUT /settings`

## Offline functionality

Document parsing, embedding, retrieval, and generation use local files and Ollama at `http://localhost:11434`. The frontend uses system fonts and makes no runtime external API calls. Internet is only needed for initial software/model installation. No API keys are used and uploaded content is not sent to a remote service.

## Evaluation

Document and chunk counts come from the local index. Latency is returned for individual chat requests. Recall@K, MRR, coverage, answer faithfulness, and evaluation history are not measured because no labeled benchmark corpus is configured. The UI marks them unavailable rather than fabricating values.

## Limitations and future work

This prototype does not provide authentication, audit trails, access controls, validated change control, OCR for scanned PDFs, or GxP validation. Similarity retrieval and small local models can miss context or produce errors. Future work could add a reviewed labeled retrieval benchmark, OCR, user roles, audit logs, and deployment hardening.

## Disclaimer

PharmaQ provides AI-assisted document search and information retrieval. AI-generated answers must be verified against approved company procedures by authorized personnel. This prototype is not a validated GxP-compliant system and does not replace regulatory review or professional judgment.
