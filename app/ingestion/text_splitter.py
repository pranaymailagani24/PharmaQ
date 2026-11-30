from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.config import CHUNK_SIZE, CHUNK_OVERLAP

def split_pages(pages, document_id, filename):
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP, add_start_index=True)
    chunks = []
    for ref, text in pages:
        if not text.strip():
            continue
        ref_type = "page" if filename.lower().endswith(".pdf") else "paragraph"
        for part in splitter.create_documents([text]):
            chunks.append((part.page_content, {"document_id": document_id, "filename": filename, "reference": ref, "reference_type": ref_type, "start_index": part.metadata.get("start_index", 0)}))
    return chunks
