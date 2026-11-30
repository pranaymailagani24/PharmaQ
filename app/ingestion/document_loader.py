from pathlib import Path
from pypdf import PdfReader
from docx import Document

def load_document(path: Path):
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        pages = PdfReader(str(path)).pages
        return [(i + 1, page.extract_text() or "") for i, page in enumerate(pages)]
    if suffix == ".docx":
        doc = Document(str(path))
        return [(i + 1, p.text) for i, p in enumerate(doc.paragraphs) if p.text.strip()]
    raise ValueError("Only PDF and DOCX files are supported.")
