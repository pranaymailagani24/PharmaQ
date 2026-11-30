import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("PHARMAQ_DATA_DIR", ROOT / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
INDEX_DIR = DATA_DIR / "vector_store"
METADATA_FILE = DATA_DIR / "metadata" / "documents.json"
ACTIVITY_FILE = DATA_DIR / "metadata" / "activity.json"
CHATS_FILE = DATA_DIR / "metadata" / "chats.json"
SETTINGS_FILE = DATA_DIR / "metadata" / "settings.json"
OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
PRIMARY_LLM_MODEL = "qwen2.5:7b"
FALLBACK_LLM_MODEL = "qwen2.5:3b"
EMBED_MODEL = "nomic-embed-text"
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))
TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "5"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "25"))
# Keep answers concise so local models finish generation sooner.
MAX_ANSWER_TOKENS = int(os.getenv("MAX_ANSWER_TOKENS", "72"))
for path in (UPLOAD_DIR, INDEX_DIR, METADATA_FILE.parent):
    path.mkdir(parents=True, exist_ok=True)
