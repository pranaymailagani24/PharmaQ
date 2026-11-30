import json, time, uuid, hashlib
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
import requests
from app.config import *
from datetime import datetime, timezone
from app.ingestion.document_loader import load_document
from app.ingestion.text_splitter import split_pages
from app.retrieval.vector_store import add_chunks, rebuild, search, chunk_count
from app.llm.local_llm import LocalLLMError, answer, answer_stream, runtime_status

router = APIRouter()
try:
    TOP_K = int(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("top_k", TOP_K))
    if not 1 <= TOP_K <= 20: TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "5"))
except (FileNotFoundError, json.JSONDecodeError, TypeError, ValueError):
    pass
def docs_read():
    try: return json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError): return []
def docs_write(d): METADATA_FILE.write_text(json.dumps(d, indent=2), encoding="utf-8")
def active_docs(docs=None): return [d for d in (docs if docs is not None else docs_read()) if not d.get("deleted_at")]
def document_chunks(docs):
    chunks=[]
    for d in docs:
        path=(UPLOAD_DIR/d["storage_name"]).resolve()
        if path.parent != UPLOAD_DIR.resolve() or not path.is_file():
            raise FileNotFoundError(f"Stored document is missing: {d['filename']}")
        chunks.extend(split_pages(load_document(path),d["id"],d["filename"]))
    return chunks
def activity_read():
    try: return json.loads(ACTIVITY_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError): return {"questions": 0, "recent": []}
def activity_write(value): ACTIVITY_FILE.write_text(json.dumps(value, indent=2), encoding="utf-8")
def chats_read():
    try: return json.loads(CHATS_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError): return []
def chats_write(value): CHATS_FILE.write_text(json.dumps(value, indent=2), encoding="utf-8")
def ollama_status():
    try:
        data=requests.get(f"{OLLAMA_URL}/api/tags", timeout=2).json(); names=[m["name"] for m in data.get("models",[])]
        return {"available":True,"models":names,"primary_llm_available":PRIMARY_LLM_MODEL in names,"fallback_llm_available":FALLBACK_LLM_MODEL in names,"embedding_available":any(x.split(":")[0] == EMBED_MODEL for x in names)}
    except Exception: return {"available":False,"models":[],"primary_llm_available":False,"fallback_llm_available":False,"embedding_available":False}
class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: list[dict] = Field(default_factory=list)
    session_id: str | None = None
class SettingsRequest(BaseModel): top_k: int = Field(ge=1, le=20)

def single_resource_context(found):
    """Use the strongest source document and return one concise, traceable citation."""
    if not found: return "", [], 0
    ranked=sorted(found,key=lambda item:float(item[1]))
    best, best_score=ranked[0]
    document_id=best.metadata.get("document_id")
    filename=best.metadata.get("filename","Unknown document")
    selected=[item for item in ranked if item[0].metadata.get("document_id",item[0].metadata.get("filename")) == (document_id or filename)][:2]
    context="\n\n".join(
        f"[{doc.metadata.get('filename',filename)} — {doc.metadata.get('reference_type','reference')} {doc.metadata.get('reference','unknown')}]\n{doc.page_content}"
        for doc, _ in selected
    )
    refs=[]
    for doc,_ in selected:
        ref=(doc.metadata.get("reference_type","reference"),str(doc.metadata.get("reference","unknown")))
        if ref not in refs: refs.append(ref)
    ref_type, ref_value=refs[0]
    location=f"{ref_type}{'s' if len(refs)>1 and ref_type in ('page','paragraph') else ''} " + ", ".join(value for _,value in refs)
    excerpt=best.page_content.strip()
    if len(excerpt)>180: excerpt=excerpt[:177].rstrip()+"..."
    source={"filename":filename,"document_id":document_id,"file_type":best.metadata.get("file_type"),"reference":best.metadata.get("reference"),"reference_type":best.metadata.get("reference_type","reference"),"location":location,"excerpt":excerpt,"distance":round(float(best_score),4)}
    return context,[source],len(selected)

@router.get("/health")
def health():
    status=ollama_status(); active=runtime_status(status["models"])
    return {"status":"ok","backend":True,"offline":True,"ollama":status,"models":{"primary_llm":PRIMARY_LLM_MODEL,"fallback_llm":FALLBACK_LLM_MODEL,"active_llm":active["active_llm_model"],"embedding":EMBED_MODEL},"fallback_active":active["fallback_active"],"fallback_reason":active["fallback_reason"]}
@router.get("/stats")
def stats():
    docs=active_docs(); activity=activity_read(); return {"documents":len(docs),"chunks":chunk_count(),"questions":activity["questions"],"recent_documents":docs[-5:][::-1],"recent_activity":activity["recent"]}
@router.get("/documents")
def list_documents(): return active_docs()
@router.get("/chats")
def list_chats():
    sessions=[s for s in chats_read() if not s.get("deleted_at")]
    return [{"id":s["id"],"title":s["title"],"created_at":s["created_at"],"updated_at":s["updated_at"],"message_count":len(s["messages"])} for s in sorted(sessions,key=lambda x:x["updated_at"],reverse=True)]
@router.get("/chats/{chat_id}")
def get_chat(chat_id:str):
    session=next((s for s in chats_read() if s["id"]==chat_id and not s.get("deleted_at")),None)
    if not session: raise HTTPException(404,"Conversation not found")
    return session
@router.delete("/chats/{chat_id}")
def delete_chat(chat_id:str):
    sessions=chats_read(); session=next((s for s in sessions if s["id"]==chat_id and not s.get("deleted_at")),None)
    if not session: raise HTTPException(404,"Conversation not found")
    session["deleted_at"]=datetime.now(timezone.utc).isoformat(timespec="seconds")
    chats_write(sessions)
    return {"deleted":chat_id}
@router.post("/chats/{chat_id}/restore")
def restore_chat(chat_id:str):
    sessions=chats_read(); session=next((s for s in sessions if s["id"]==chat_id),None)
    if not session: raise HTTPException(404,"Conversation not found in Recycle Bin")
    if not session.get("deleted_at"): raise HTTPException(409,"Conversation is already active")
    session.pop("deleted_at",None); chats_write(sessions)
    return {"restored":chat_id}
@router.get("/trash")
def list_trash():
    deleted_docs=[d for d in docs_read() if d.get("deleted_at")]
    deleted_chats=[s for s in chats_read() if s.get("deleted_at")]
    return {
        "documents":deleted_docs,
        "chats":[{"id":s["id"],"title":s["title"],"created_at":s["created_at"],"updated_at":s["updated_at"],"deleted_at":s["deleted_at"],"message_count":len(s["messages"])} for s in sorted(deleted_chats,key=lambda x:x["deleted_at"],reverse=True)],
    }
@router.post("/documents/upload")
async def upload(files: list[UploadFile] = File(...)):
    results=[]; docs=docs_read()
    for file in files:
        name=Path(file.filename or "").name
        if Path(name).suffix.lower() not in (".pdf",".docx"): results.append({"filename":name,"error":"Only PDF and DOCX files are supported."}); continue
        raw=await file.read(MAX_UPLOAD_MB*1024*1024+1)
        if not raw: results.append({"filename":name,"error":"File is empty."}); continue
        if len(raw)>MAX_UPLOAD_MB*1024*1024: results.append({"filename":name,"error":f"File exceeds {MAX_UPLOAD_MB} MB."}); continue
        digest=hashlib.sha256(raw).hexdigest()
        if any(d["sha256"]==digest for d in docs): results.append({"filename":name,"error":"This file has already been uploaded."}); continue
        doc_id=str(uuid.uuid4()); safe_name=f"{doc_id}{Path(name).suffix.lower()}"; path=UPLOAD_DIR/safe_name
        path.write_bytes(raw)
        try:
            pages=load_document(path); chunks=split_pages(pages,doc_id,name)
            if not chunks: raise ValueError("No extractable text was found in the document.")
            add_chunks(chunks)
            meta={"id":doc_id,"filename":name,"file_type":Path(name).suffix[1:].upper(),"uploaded_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"chunks":len(chunks),"sha256":digest,"storage_name":safe_name,"questions":0}
            docs.append(meta); docs_write(docs); results.append(meta)
        except Exception as e:
            path.unlink(missing_ok=True); results.append({"filename":name,"error":str(e)})
    if not any("id" in x for x in results): raise HTTPException(400, {"results":results})
    return {"results":results}
@router.get("/documents/{document_id}")
def get_document(document_id:str):
    d=next((x for x in active_docs() if x["id"]==document_id),None)
    if not d: raise HTTPException(404,"Document not found")
    return d
@router.get("/documents/{document_id}/file")
def get_document_file(document_id:str):
    d=next((x for x in active_docs() if x["id"]==document_id),None)
    if not d: raise HTTPException(404,"Document not found")
    path=(UPLOAD_DIR/d["storage_name"]).resolve()
    if path.parent != UPLOAD_DIR.resolve() or not path.is_file(): raise HTTPException(404,"Document file not found")
    media_type="application/pdf" if path.suffix.lower()==".pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return FileResponse(path,media_type=media_type,filename=d["filename"],content_disposition_type="inline" if media_type=="application/pdf" else "attachment")
@router.delete("/documents/{document_id}")
def delete_document(document_id:str):
    docs=docs_read(); document=next((d for d in docs if d["id"]==document_id and not d.get("deleted_at")),None)
    if not document: raise HTTPException(404,"Document not found")
    remaining=[d for d in docs if d["id"]!=document_id and not d.get("deleted_at")]
    try: rebuild(document_chunks(remaining))
    except Exception as e: raise HTTPException(500,f"Could not safely rebuild vector index: {e}")
    document["deleted_at"]=datetime.now(timezone.utc).isoformat(timespec="seconds")
    docs_write(docs)
    return {"deleted":document_id,"recoverable":True}
@router.post("/documents/{document_id}/restore")
def restore_document(document_id:str):
    docs=docs_read(); document=next((d for d in docs if d["id"]==document_id),None)
    if not document or not document.get("deleted_at"): raise HTTPException(404,"Document not found in Recycle Bin")
    active=[d for d in docs if not d.get("deleted_at")]
    try: rebuild(document_chunks([*active,document]))
    except Exception as e: raise HTTPException(500,f"Could not restore document to the search index: {e}")
    document.pop("deleted_at",None); docs_write(docs)
    return {"restored":document_id}
@router.post("/chat")
def chat(request:ChatRequest):
    sessions=chats_read()
    session=next((s for s in sessions if s["id"]==request.session_id and not s.get("deleted_at")),None) if request.session_id else None
    if request.session_id and session is None: raise HTTPException(404,"Conversation not found")
    status=ollama_status()
    if not status["available"]: raise HTTPException(503,"Ollama is unavailable. Start Ollama locally and try again.")
    if not status["embedding_available"]:
        raise HTTPException(503,f"Embedding model {EMBED_MODEL} is unavailable. Install it with `ollama pull {EMBED_MODEL}` while online; PharmaQ will not download models automatically.")
    if not runtime_status(status["models"])["active_llm_model"]:
        raise HTTPException(503,f"Both configured LLM models are unavailable. Install {PRIMARY_LLM_MODEL} or {FALLBACK_LLM_MODEL} with Ollama while online; PharmaQ will not download models automatically.")
    start=time.perf_counter()
    try: found=search(request.question,TOP_K)
    except Exception as e: raise HTTPException(503,f"Local embedding or vector search failed: {e}")
    context,sources,used_chunks=single_resource_context(found)
    if not found:
        result="The uploaded documents do not contain sufficient information to answer this question."
    else:
        try:
            history=[{"role":m["role"],"content":m["content"]} for m in (session["messages"][-8:] if session else request.history[-8:])]
            result=answer(request.question,context,history,installed_models=status["models"])
        except LocalLLMError as e: raise HTTPException(503,str(e))
        except Exception as e: raise HTTPException(503,f"Local Qwen generation failed: {e}")
    docs=docs_read()
    for doc in docs:
        if any(s["filename"]==doc["filename"] for s in sources): doc["questions"]=doc.get("questions",0)+1
    docs_write(docs)
    activity=activity_read(); activity["questions"]+=1
    activity["recent"].insert(0,{"question":request.question,"answer":result,"created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"sources":len(sources),"source_refs":[{"filename":s["filename"],"reference":s["reference"],"reference_type":s["reference_type"]} for s in sources],"latency_ms":round((time.perf_counter()-start)*1000)})
    activity["recent"]=activity["recent"][:500]; activity_write(activity)
    elapsed=round((time.perf_counter()-start)*1000)
    now=datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    if session is None:
        session={"id":str(uuid.uuid4()),"title":request.question[:72],"created_at":now,"updated_at":now,"messages":[]}
        sessions.append(session)
    session["messages"].extend([
        {"role":"user","content":request.question,"created_at":now},
        {"role":"assistant","content":result,"sources":sources,"latency_ms":elapsed,"created_at":now},
    ])
    session["updated_at"]=now
    chats_write(sessions)
    active=runtime_status(status["models"])
    return {"answer":result,"sources":sources,"retrieved_chunks":len(found),"used_chunks":used_chunks,"latency_ms":elapsed,"offline":True,"session_id":session["id"],"title":session["title"],"active_llm_model":active["active_llm_model"],"fallback_active":active["fallback_active"],"fallback_reason":active["fallback_reason"]}
@router.post("/chat/stream")
def chat_stream(request:ChatRequest):
    sessions=chats_read()
    session=next((s for s in sessions if s["id"]==request.session_id and not s.get("deleted_at")),None) if request.session_id else None
    if request.session_id and session is None: raise HTTPException(404,"Conversation not found")
    status=ollama_status()
    if not status["available"]: raise HTTPException(503,"Ollama is unavailable. Start Ollama locally and try again.")
    if not status["embedding_available"]:
        raise HTTPException(503,f"Embedding model {EMBED_MODEL} is unavailable. Install it with `ollama pull {EMBED_MODEL}` while online; PharmaQ will not download models automatically.")
    if not runtime_status(status["models"])["active_llm_model"]:
        raise HTTPException(503,f"Both configured LLM models are unavailable. Install {PRIMARY_LLM_MODEL} or {FALLBACK_LLM_MODEL} with Ollama while online; PharmaQ will not download models automatically.")

    def event_stream():
        start=time.perf_counter()
        def event(value): return json.dumps(value,ensure_ascii=False)+"\n"
        yield event({"type":"status","text":"Searching your documents…"})
        try: found=search(request.question,TOP_K)
        except Exception as e:
            yield event({"type":"error","message":f"Local embedding or vector search failed: {e}"})
            return
        context,sources,used_chunks=single_resource_context(found)
        if not found:
            result="The uploaded documents do not contain sufficient information to answer this question."
            yield event({"type":"delta","text":result})
        else:
            yield event({"type":"status","text":"Generating answer…"})
            history=[{"role":m["role"],"content":m["content"]} for m in (session["messages"][-8:] if session else request.history[-8:])]
            parts=[]
            try:
                for part in answer_stream(request.question,context,history,installed_models=status["models"]):
                    parts.append(part)
                    yield event({"type":"delta","text":part})
            except LocalLLMError as e:
                yield event({"type":"error","message":str(e)})
                return
            result="".join(parts)

        docs=docs_read()
        for doc in docs:
            if not doc.get("deleted_at") and any(s["filename"]==doc["filename"] for s in sources):
                doc["questions"]=doc.get("questions",0)+1
        docs_write(docs)
        elapsed=round((time.perf_counter()-start)*1000)
        now=datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        activity=activity_read(); activity["questions"]+=1
        activity["recent"].insert(0,{"question":request.question,"answer":result,"created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"sources":len(sources),"source_refs":[{"filename":s["filename"],"reference":s["reference"],"reference_type":s["reference_type"]} for s in sources],"latency_ms":elapsed})
        activity["recent"]=activity["recent"][:500]; activity_write(activity)
        if session is None:
            session={"id":str(uuid.uuid4()),"title":request.question[:72],"created_at":now,"updated_at":now,"messages":[]}
            sessions.append(session)
        session["messages"].extend([
            {"role":"user","content":request.question,"created_at":now},
            {"role":"assistant","content":result,"sources":sources,"latency_ms":elapsed,"created_at":now},
        ])
        session["updated_at"]=now
        chats_write(sessions)
        active=runtime_status(status["models"])
        yield event({"type":"done","answer":result,"sources":sources,"retrieved_chunks":len(found),"used_chunks":used_chunks,"latency_ms":elapsed,"offline":True,"session_id":session["id"],"title":session["title"],"active_llm_model":active["active_llm_model"],"fallback_active":active["fallback_active"],"fallback_reason":active["fallback_reason"]})

    return StreamingResponse(event_stream(),media_type="application/x-ndjson",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
@router.get("/evaluation")
def evaluation(): return {"documents":len(docs_read()),"chunks":chunk_count(),"retrieval_latency_ms":None,"retrieved_chunks":None,"source_coverage":None,"recall_at_k":None,"mrr":None,"history":[],"note":"No labeled evaluation questions are configured. Retrieval quality scores are not measured."}
@router.get("/settings")
def settings():
    status=ollama_status(); active=runtime_status(status["models"])
    return {"version":"1.0.0","ollama":status,"primary_llm_model":PRIMARY_LLM_MODEL,"fallback_llm_model":FALLBACK_LLM_MODEL,"active_llm_model":active["active_llm_model"],"fallback_active":active["fallback_active"],"fallback_reason":active["fallback_reason"],"embedding_model":EMBED_MODEL,"vector_store_location":str(INDEX_DIR),"chunk_size":CHUNK_SIZE,"chunk_overlap":CHUNK_OVERLAP,"top_k":TOP_K,"offline_only":True}
@router.put("/settings")
def update_settings(req:SettingsRequest):
    global TOP_K
    TOP_K=req.top_k
    SETTINGS_FILE.write_text(json.dumps({"top_k":TOP_K},indent=2),encoding="utf-8")
    return {"top_k":TOP_K}
