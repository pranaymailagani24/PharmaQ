from functools import lru_cache
from langchain_ollama import OllamaEmbeddings
from app.config import OLLAMA_URL, EMBED_MODEL

@lru_cache(maxsize=1)
def embeddings():
    return OllamaEmbeddings(model=EMBED_MODEL, base_url=OLLAMA_URL, keep_alive=600)
