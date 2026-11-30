import json
import shutil
from pathlib import Path
from langchain_core.documents import Document
from langchain_community.vectorstores import FAISS
from app.config import INDEX_DIR
from app.embeddings.embedding_service import embeddings

_store_cache = None
_store_mtime_ns = None

def index_file(): return INDEX_DIR / "index.faiss"
def load_store():
    global _store_cache, _store_mtime_ns
    path=index_file()
    if not path.exists():
        _store_cache=None; _store_mtime_ns=None
        return None
    modified=path.stat().st_mtime_ns
    if _store_cache is not None and _store_mtime_ns==modified: return _store_cache
    _store_cache=FAISS.load_local(str(INDEX_DIR), embeddings(), allow_dangerous_deserialization=True)
    _store_mtime_ns=modified
    return _store_cache

def _remember_store(store):
    global _store_cache, _store_mtime_ns
    _store_cache=store
    _store_mtime_ns=index_file().stat().st_mtime_ns if index_file().exists() else None

def add_chunks(chunks):
    docs = [Document(page_content=t, metadata=m) for t, m in chunks]
    if not docs: return
    store = load_store()
    if store is None: store = FAISS.from_documents(docs, embeddings())
    else: store.add_documents(docs)
    store.save_local(str(INDEX_DIR))
    _remember_store(store)
def rebuild(chunks):
    global _store_cache, _store_mtime_ns
    docs = [Document(page_content=t, metadata=m) for t, m in chunks]
    staging = INDEX_DIR.with_name(INDEX_DIR.name + "_rebuild")
    if staging.exists(): shutil.rmtree(staging)
    if docs: FAISS.from_documents(docs, embeddings()).save_local(str(staging))
    # Only replace the live index after all remaining chunks were embedded successfully.
    if INDEX_DIR.exists(): shutil.rmtree(INDEX_DIR)
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    if docs:
        for item in staging.iterdir(): shutil.move(str(item), INDEX_DIR / item.name)
        staging.rmdir()
    _store_cache=None; _store_mtime_ns=None
def search(query, k):
    store = load_store()
    return [] if store is None else store.similarity_search_with_score(query, k=k)
def chunk_count():
    store = load_store()
    return 0 if store is None else store.index.ntotal
