import { ChangeEvent, useEffect, useRef, useState } from 'react';
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { Activity, Bot, CheckCircle2, ChevronRight, FileText, LayoutDashboard, Loader2, MessageSquare, Plus, Send, Settings as SettingsIcon, ShieldCheck, UploadCloud, WifiOff, X, AlertCircle, Trash2, RotateCcw } from 'lucide-react';
import { api, Doc } from './services/api';

type Source = { filename: string; document_id?: string; reference: number; reference_type?: string; location?: string; excerpt?: string; distance?: number };
type ChatMessage = { role: 'user' | 'assistant'; content: string; created_at?: string; sources?: Source[]; latency_ms?: number };
type ChatSummary = { id: string; title: string; created_at: string; updated_at: string; message_count: number; deleted_at?: string };
type TrashData = { documents: Array<Doc & { deleted_at: string }>; chats: ChatSummary[] };
type ChatSession = ChatSummary & { messages: ChatMessage[] };
type ActivityItem = { question: string; answer?: string; created_at: string; sources: number; source_refs?: Source[]; latency_ms?: number };
type Stats = { documents: number; chunks: number; questions: number; recent_activity: ActivityItem[] };
type Health = { ollama: { available: boolean; primary_llm_available: boolean; fallback_llm_available: boolean; embedding_available: boolean }; models: { primary_llm: string; fallback_llm: string; active_llm: string | null; embedding: string }; fallback_active: boolean; fallback_reason: string | null };
type Message = { role: 'user' | 'assistant'; content: string; sources?: Source[]; latency?: number };

const disclaimer = 'PharmaQ provides AI-assisted document search and information retrieval. AI-generated answers must be verified against approved company procedures by authorized personnel. This prototype is not a validated GxP-compliant system and does not replace regulatory review or professional judgment.';

function App() {
  const [stats, setStats] = useState<Stats>({ documents: 0, chunks: 0, questions: 0, recent_activity: [] });
  const [health, setHealth] = useState<Health | null>(null);
  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [selectedChatId, setSelectedChatId] = useState<string | null>(null);
  const [draftKey, setDraftKey] = useState(0);
  const [error, setError] = useState('');
  const location = useLocation();
  const navigate = useNavigate();

  const refresh = async () => {
    try {
      const [s, h, c] = await Promise.all([api.get('/stats'), api.get('/health'), api.get('/chats')]);
      setStats(s.data); setHealth(h.data); setChats(c.data); setError('');
    } catch { setError('Cannot reach the PharmaQ backend. Start FastAPI using the command in the README.'); }
  };
  useEffect(() => { refresh(); }, [location.pathname]);

  function newChat() {
    setSelectedChatId(null);
    setDraftKey(value => value + 1);
    navigate('/assistant');
  }
  function openChat(id: string) {
    setSelectedChatId(id);
    navigate('/assistant');
  }
  const title = location.pathname === '/overview' ? 'Overview' : location.pathname === '/recycle-bin' ? 'Recycle Bin' : location.pathname === '/settings' ? 'System settings' : 'AI Assistant';

  return <div className="shell">
    <aside className="sidebar">
      <NavLink className="brand" to="/assistant" onClick={newChat}>
        <span className="brand-icon"><ShieldCheck size={21} /></span>
        <span><b>PharmaQ</b><small>KNOWLEDGE ASSISTANT</small></span>
      </NavLink>
      <div className="nav-label">WORKSPACE</div>
      <button className="new-chat" onClick={newChat}><Plus size={17} />New chat</button>
      <nav className="main-nav"><NavLink to="/assistant" onClick={() => { if (selectedChatId) setSelectedChatId(null); }}><MessageSquare size={17} />AI Assistant</NavLink></nav>
      <div className="conversation-list">
        <div className="conversation-label">YOUR CHATS</div>
        {chats.length ? chats.map(chat => <button className={`conversation-link ${selectedChatId === chat.id && location.pathname === '/assistant' ? 'selected' : ''}`} key={chat.id} title={chat.title} onClick={() => openChat(chat.id)}><MessageSquare size={14} /><span>{chat.title}</span></button>) : <div className="no-chats">Your saved chats will appear here.</div>}
      </div>
      <div className="sidebar-bottom">
        <NavLink to="/overview"><LayoutDashboard size={17} />Overview</NavLink>
        <NavLink to="/settings"><SettingsIcon size={17} />System settings</NavLink>
        <div className="offline"><span className={health?.ollama.available ? 'dot' : 'dot red'} /> Local and private<br /><small>AI runs on this device</small></div>
      </div>
    </aside>

    <main>
      <header>
        <div><div className="crumb">PHARMAQ <ChevronRight size={13} /> {title.toUpperCase()}</div><h1>{title}</h1></div>
        <div className="top-status"><span className={health?.ollama.available ? 'dot' : 'dot red'} />{health?.ollama.available ? 'Ollama connected' : 'Ollama unavailable'}<span className="sep" /><WifiOff size={15} />Offline mode</div>
      </header>
      {error && <div className="alert"><AlertCircle size={17} />{error}<button onClick={refresh}>Retry</button></div>}
      {health && !health.ollama.available && <div className="runtime-error"><AlertCircle size={17} /><span><b>Ollama is unavailable.</b> Start the local Ollama service to use PharmaQ.</span></div>}
      {health?.ollama.available && !health.ollama.embedding_available && <div className="runtime-error"><AlertCircle size={17} /><span><b>Embedding model missing.</b> Install <code>nomic-embed-text</code> locally; PharmaQ will not download models.</span></div>}
      {health?.ollama.available && !health.models.active_llm && <div className="runtime-error"><AlertCircle size={17} /><span><b>Both Qwen models are unavailable.</b> Install <code>qwen2.5:7b</code> or <code>qwen2.5:3b</code> in Ollama.</span></div>}
      {health?.fallback_active && <div className="fallback-notice"><AlertCircle size={17} /><span><b>Fallback model active: {health.models.active_llm}.</b> {health.fallback_reason}</span></div>}
      <Routes>
        <Route path="/" element={<Navigate to="/assistant" replace />} />
        <Route path="/assistant" element={<Assistant key={`${draftKey}-${selectedChatId || 'fresh'}`} sessionId={selectedChatId} stats={stats} health={health} onSessionCreated={setSelectedChatId} onNewChat={newChat} refresh={refresh} />} />
        <Route path="/overview" element={<Overview stats={stats} chats={chats} onOpenChat={openChat} onChatDeleted={id => { if (selectedChatId === id) setSelectedChatId(null); }} onOpenRecycleBin={() => navigate('/recycle-bin')} refresh={refresh} />} />
        <Route path="/recycle-bin" element={<RecycleBin refresh={refresh} />} />
        <Route path="/settings" element={<Settings health={health} />} />
        <Route path="*" element={<Navigate to="/assistant" replace />} />
      </Routes>
      <footer>{disclaimer}</footer>
    </main>
  </div>;
}

function Assistant({ sessionId, stats, health, onSessionCreated, onNewChat, refresh }: { sessionId: string | null; stats: Stats; health: Health | null; onSessionCreated: (id: string) => void; onNewChat: () => void; refresh: () => Promise<void> }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const [streamStatus, setStreamStatus] = useState('Searching local documents…');
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState('');
  const [uploadNotice, setUploadNotice] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!sessionId) { setMessages([]); return; }
    api.get(`/chats/${sessionId}`).then(response => {
      const session = response.data as ChatSession;
      setMessages(session.messages.map(message => ({ role: message.role, content: message.content, sources: message.sources, latency: message.latency_ms })));
    }).catch(() => setError('Could not open this saved conversation.'));
  }, [sessionId]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages, busy]);

  async function uploadFiles(event: ChangeEvent<HTMLInputElement>) {
    const files = event.target.files;
    if (!files?.length) return;
    setUploading(true); setProgress(0); setError(''); setUploadNotice('');
    const form = new FormData(); Array.from(files).forEach(file => form.append('files', file));
    try {
      const response = await api.post('/documents/upload', form, { headers: { 'Content-Type': 'multipart/form-data' }, onUploadProgress: e => { if (e.total) setProgress(Math.round(e.loaded / e.total * 100)); } });
      const results = response.data.results as Array<{ id?: string; filename: string; error?: string }>;
      const uploaded = results.filter(result => result.id).map(result => result.filename);
      if (uploaded.length) setUploadNotice(`${uploaded.join(', ')} ${uploaded.length === 1 ? 'was' : 'were'} uploaded and indexed successfully.`);
      const failures = results.filter(result => result.error);
      if (failures.length) setError(failures.map(result => `${result.filename}: ${result.error}`).join(' · '));
      await refresh();
    } catch (e: any) { setError(typeof e.response?.data?.detail === 'string' ? e.response.data.detail : 'Upload failed. Check the file type and backend connection.'); }
    finally { setUploading(false); if (fileInput.current) fileInput.current.value = ''; }
  }

  async function send() {
    if (!question.trim() || busy) return;
    const prompt = question.trim();
    setMessages(current => [...current, { role: 'user', content: prompt }]);
    setQuestion(''); setBusy(true); setStreamStatus('Searching local documents…'); setError('');
    try {
      const response = await fetch(`${api.defaults.baseURL}/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: prompt, session_id: sessionId }),
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(typeof payload.detail === 'string' ? payload.detail : 'Could not generate a local answer. Check Ollama and model availability.');
      }
      if (!response.body) throw new Error('This browser could not read the streaming response.');
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let completed: any = null;
      function handleLine(line: string) {
        if (!line.trim()) return;
        const event = JSON.parse(line);
        if (event.type === 'status') setStreamStatus(event.text);
        if (event.type === 'error') throw new Error(event.message || 'Answer generation failed.');
        if (event.type === 'delta') setMessages(current => {
          const last = current[current.length - 1];
          return last?.role === 'assistant' ? [...current.slice(0, -1), { ...last, content: last.content + event.text }] : [...current, { role: 'assistant', content: event.text }];
        });
        if (event.type === 'done') {
          completed = event;
          setMessages(current => {
            const last = current[current.length - 1];
            return last?.role === 'assistant' ? [...current.slice(0, -1), { ...last, content: event.answer, sources: event.sources, latency: event.latency_ms }] : [...current, { role: 'assistant', content: event.answer, sources: event.sources, latency: event.latency_ms }];
          });
        }
      }
      while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';
        lines.forEach(handleLine);
        if (done) break;
      }
      if (buffer.trim()) handleLine(buffer);
      if (!completed) throw new Error('The answer stream ended before completion.');
      if (!sessionId) onSessionCreated(completed.session_id);
      await refresh();
    } catch (e: any) {
      setError(e.message || 'Could not generate a local answer. Check Ollama and model availability.');
    }
    finally { setBusy(false); }
  }

  const uploadLabel = uploading ? (progress >= 100 ? 'Indexing…' : `Uploading ${progress}%`) : 'Upload files';
  return <section className="assistant-page"><div className="chat-wrap">
    <div className="chat-head">
      <div className="assistant-avatar"><Bot size={19} /></div>
        <div className="assistant-heading"><b>{sessionId ? 'Saved conversation' : 'New conversation'}</b><small><span className={stats.documents ? 'dot' : 'dot red'} />{stats.documents} documents indexed · Active LLM: {health?.models.active_llm || 'Unavailable'}</small></div>
      <label className={`secondary upload-inline ${uploading ? 'is-busy' : ''}`}>{uploading ? <Loader2 className="spin" size={15} /> : <UploadCloud size={16} />}{uploadLabel}<input ref={fileInput} type="file" accept=".pdf,.docx" multiple disabled={uploading} onChange={uploadFiles} /></label>
      <button className="secondary clear" onClick={onNewChat}>New chat</button>
    </div>
    {uploadNotice && <div className="chat-success" role="status" aria-live="polite"><CheckCircle2 size={16} /><span>{uploadNotice}</span><button aria-label="Dismiss upload confirmation" onClick={() => setUploadNotice('')}><X size={15} /></button></div>}
    {error && <div className="chat-error"><AlertCircle size={16} />{error}<button onClick={() => setError('')}><X size={15} /></button></div>}
    <div className="chat-body">
      {!messages.length && <div className="chat-empty"><div className="assistant-avatar big"><Bot /></div><h2>Ask your quality documents</h2><p>Upload PDFs or Word files, then ask a question. Answers are grounded in retrieved passages from your local documents.</p><button className="empty-upload" onClick={() => fileInput.current?.click()}><UploadCloud size={15} />Upload your first document</button><div className="suggestions">{['What do my uploaded documents say about deviations?', 'Summarize the key steps in an SOP', 'What does the quality policy say?'].map(text => <button key={text} onClick={() => setQuestion(text)}>{text}<ChevronRight size={14} /></button>)}</div></div>}
      {messages.map((message, index) => <div className={`message ${message.role}`} key={`${index}-${message.role}`}><div className="message-avatar">{message.role === 'user' ? 'You' : <Bot size={16} />}</div><div className="message-content"><div className="bubble">{message.content}</div>{!!message.sources?.length && <div className="sources"><b>Source resource · {message.sources.length}</b>{message.sources.map((source, i) => <details className="source" key={`${source.filename}-${i}`}><summary><FileText size={15} /><span><b>{source.filename}</b><small>{source.location || `${source.reference_type || 'reference'} ${source.reference}`}</small></span><ChevronRight size={14} className="source-chevron" /></summary>{source.excerpt && <p>{source.excerpt}</p>}{source.document_id && source.filename.toLowerCase().endsWith('.pdf') && <a className="source-open" href={`${api.defaults.baseURL}/documents/${source.document_id}/file`} target="_blank" rel="noreferrer">Open PDF</a>}</details>)}{message.latency && <small>Retrieval and generation: {message.latency} ms</small>}</div>}</div></div>)}
      {busy && messages[messages.length - 1]?.role === 'user' && <div className="message assistant"><div className="message-avatar"><Bot size={16} /></div><div className="bubble thinking"><Loader2 className="spin" size={16} />{streamStatus}</div></div>}<div ref={endRef} />
    </div>
    <div className="composer"><textarea value={question} onChange={event => setQuestion(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); send(); } }} placeholder="Ask a question about your documents…" /><button className="send" disabled={!question.trim() || busy} onClick={send}><Send size={16} />Send</button></div>
    <div className="chat-note">AI answers can be incomplete. Verify information against approved procedures.</div>
  </div></section>;
}

function Overview({ stats, chats, onOpenChat, onChatDeleted, onOpenRecycleBin, refresh }: { stats: Stats; chats: ChatSummary[]; onOpenChat: (id: string) => void; onChatDeleted: (id: string) => void; onOpenRecycleBin: () => void; refresh: () => Promise<void> }) {
  const [documents, setDocuments] = useState<Doc[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deletingChatId, setDeletingChatId] = useState<string | null>(null);
  async function loadLists() {
    try {
      const response = await api.get('/documents');
      setDocuments(response.data); setLoadError('');
    } catch { setLoadError('Could not refresh documents.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { loadLists(); }, []);
  async function deleteDocument(document: Doc) {
    if (!window.confirm(`Move “${document.filename}” to the Recycle Bin? It will be removed from search and can be restored later.`)) return;
    setDeletingId(document.id); setLoadError('');
    try {
      await api.delete(`/documents/${document.id}`);
      await loadLists(); await refresh();
    } catch (e: any) {
      setLoadError(e.response?.data?.detail || `Could not delete ${document.filename}.`);
    } finally { setDeletingId(null); }
  }
  async function deleteChat(chat: ChatSummary) {
    if (!window.confirm(`Move the conversation “${chat.title}” to the Recycle Bin? It can be restored later.`)) return;
    setDeletingChatId(chat.id); setLoadError('');
    try {
      await api.delete(`/chats/${chat.id}`);
      onChatDeleted(chat.id);
      await loadLists(); await refresh();
    } catch (e: any) {
      setLoadError(e.response?.data?.detail || `Could not delete the conversation “${chat.title}”.`);
    } finally { setDeletingChatId(null); }
  }
  return <section>
    <div className="page-intro overview-intro"><div><h2>Your workspace</h2><p>Previously uploaded files and saved assistant conversations.</p></div><div className="overview-counts"><span><FileText size={15} />{stats.documents} documents</span><span><MessageSquare size={15} />{stats.questions} questions</span></div></div>
    <div className="overview-grid">
      <div className="card overview-panel"><div className="card-head"><div><h3>Uploaded documents</h3><p>Files stored and indexed on this device</p></div><span className="panel-count">{documents.length}</span></div>{loadError && <div className="panel-error">{loadError}</div>}{loading ? <div className="panel-empty"><Loader2 className="spin" size={17} />Loading documents…</div> : documents.length ? <div className="overview-list">{documents.map(document => <div className="overview-document" key={document.id}><span className="overview-file-icon"><FileText size={17} /></span><div><b>{document.filename}</b><small>{document.file_type} · {document.chunks} indexed chunks · {new Date(document.uploaded_at).toLocaleDateString()}</small></div><button className="delete-document" title={`Delete ${document.filename}`} aria-label={`Delete ${document.filename}`} disabled={deletingId !== null} onClick={() => deleteDocument(document)}>{deletingId === document.id ? <Loader2 className="spin" size={16} /> : <Trash2 size={16} />}</button></div>)}</div> : <div className="panel-empty"><FileText size={21} /><b>No uploaded documents yet</b><span>Add a PDF or DOCX from AI Assistant to get started.</span></div>}</div>
      <div className="card overview-panel"><div className="card-head"><div><h3>Chat history</h3><p>Saved conversations on this device</p></div><span className="panel-count">{chats.length}</span></div>{chats.length ? <div className="history-list">{chats.map(chat => <div className="saved-chat-entry" key={chat.id}><button className="saved-chat-row" onClick={() => onOpenChat(chat.id)}><span className="history-icon"><MessageSquare size={15} /></span><span className="history-question"><b>{chat.title}</b><small>{new Date(chat.updated_at).toLocaleString()} · {chat.message_count / 2} exchanges</small></span><ChevronRight className="history-chevron" size={16} /></button><button className="delete-document delete-chat" title={`Delete conversation: ${chat.title}`} aria-label={`Delete conversation: ${chat.title}`} disabled={deletingChatId !== null} onClick={() => deleteChat(chat)}>{deletingChatId === chat.id ? <Loader2 className="spin" size={16} /> : <Trash2 size={16} />}</button></div>)}</div> : <div className="panel-empty"><MessageSquare size={21} /><b>No chat history yet</b><span>Your conversations will be saved here automatically.</span></div>}</div>
    </div>
    <div className="overview-note"><Activity size={15} />Your documents and conversations remain on this device.</div>
    <div className="overview-recycle-action"><button className="secondary" onClick={onOpenRecycleBin}><Trash2 size={15} />Open Recycle Bin</button></div>
  </section>;
}

function RecycleBin({ refresh }: { refresh: () => Promise<void> }) {
  const [trash, setTrash] = useState<TrashData>({ documents: [], chats: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [restoringId, setRestoringId] = useState<string | null>(null);
  const [restoringChatId, setRestoringChatId] = useState<string | null>(null);
  async function loadTrash() {
    try { const response = await api.get('/trash'); setTrash(response.data); setError(''); }
    catch { setError('Could not load the Recycle Bin. Check the backend connection and try again.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { loadTrash(); }, []);
  async function restoreDocument(document: TrashData['documents'][number]) {
    setRestoringId(document.id); setError('');
    try { await api.post(`/documents/${document.id}/restore`); await loadTrash(); await refresh(); }
    catch (e: any) { setError(e.response?.data?.detail || `Could not restore ${document.filename}.`); }
    finally { setRestoringId(null); }
  }
  async function restoreChat(chat: ChatSummary) {
    setRestoringChatId(chat.id); setError('');
    try { await api.post(`/chats/${chat.id}/restore`); await loadTrash(); await refresh(); }
    catch (e: any) { setError(e.response?.data?.detail || `Could not restore the conversation “${chat.title}”.`); }
    finally { setRestoringChatId(null); }
  }
  return <section>
    <div className="page-intro overview-intro"><div><h2>Recycle Bin</h2><p>Restore deleted documents and conversations to your workspace.</p></div><div className="overview-counts"><span><FileText size={15} />{trash.documents.length} documents</span><span><MessageSquare size={15} />{trash.chats.length} conversations</span></div></div>
    {error && <div className="panel-error recycle-error">{error}<button onClick={loadTrash}>Retry</button></div>}
    <div className="overview-grid recycle-grid">
      <div className="card overview-panel"><div className="card-head"><div><h3>Deleted documents</h3><p>Restoring re-adds the document to search.</p></div><span className="panel-count">{trash.documents.length}</span></div>{loading ? <div className="panel-empty"><Loader2 className="spin" size={17} />Loading deleted documents…</div> : trash.documents.length ? <div className="recycle-list">{trash.documents.map(document => <div className="recycle-row" key={document.id}><span className="overview-file-icon"><FileText size={16} /></span><div><b>{document.filename}</b><small>{document.file_type} · moved {new Date(document.deleted_at).toLocaleString()}</small></div><button className="restore-item" disabled={restoringId !== null || restoringChatId !== null} onClick={() => restoreDocument(document)}>{restoringId === document.id ? <Loader2 className="spin" size={15} /> : <RotateCcw size={15} />}Restore</button></div>)}</div> : <div className="panel-empty"><FileText size={21} /><b>No deleted documents</b><span>Deleted PDFs and Word files will appear here.</span></div>}</div>
      <div className="card overview-panel"><div className="card-head"><div><h3>Deleted conversations</h3><p>Restoring returns them to chat history.</p></div><span className="panel-count">{trash.chats.length}</span></div>{loading ? <div className="panel-empty"><Loader2 className="spin" size={17} />Loading deleted conversations…</div> : trash.chats.length ? <div className="recycle-list">{trash.chats.map(chat => <div className="recycle-row" key={chat.id}><span className="history-icon"><MessageSquare size={15} /></span><div><b>{chat.title}</b><small>Moved {new Date(chat.deleted_at || '').toLocaleString()} · {chat.message_count / 2} exchanges</small></div><button className="restore-item" disabled={restoringId !== null || restoringChatId !== null} onClick={() => restoreChat(chat)}>{restoringChatId === chat.id ? <Loader2 className="spin" size={15} /> : <RotateCcw size={15} />}Restore</button></div>)}</div> : <div className="panel-empty"><MessageSquare size={21} /><b>No deleted conversations</b><span>Deleted chats will appear here.</span></div>}</div>
    </div>
    <div className="overview-note"><RotateCcw size={15} />Items stay in the Recycle Bin until you restore them.</div>
  </section>;
}

function Settings({ health }: { health: Health | null }) {
  const [data, setData] = useState<any>(null);
  const [topK, setTopK] = useState(5);
  const [saved, setSaved] = useState(false);
  useEffect(() => { api.get('/settings').then(response => { setData(response.data); setTopK(response.data.top_k); }).catch(() => setData({ error: 'Backend unavailable' })); }, []);
  async function save() { try { await api.put('/settings', { top_k: topK }); setSaved(true); setTimeout(() => setSaved(false), 1800); } catch { setData({ ...data, error: 'Could not save this setting.' }); } }
  return <section><div className="page-intro"><div><h2>System settings</h2><p>Local model status and retrieval preferences.</p></div></div><div className="grid2">
    <div className="card"><h3>Local AI runtime</h3><p className="muted">PharmaQ uses only the configured local Ollama models.</p><div className="setting"><span>Application version</span><b>{data?.version || '1.0.0'}</b></div><div className="setting"><span>Ollama connection</span><b className={health?.ollama.available ? 'green-text' : 'red-text'}>{health?.ollama.available ? 'Connected' : 'Unavailable'}</b></div><div className="setting"><span>Primary LLM</span><b>{data?.primary_llm_model || 'qwen2.5:7b'} · {health?.ollama.primary_llm_available ? 'Available' : 'Unavailable'}</b></div><div className="setting"><span>Fallback LLM</span><b>{data?.fallback_llm_model || 'qwen2.5:3b'} · {health?.ollama.fallback_llm_available ? 'Available' : 'Unavailable'}</b></div><div className="setting"><span>Active LLM</span><b className={data?.fallback_active ? 'fallback-text' : 'green-text'}>{data?.active_llm_model || 'Unavailable'}{data?.fallback_active ? ' · Fallback active' : ''}</b></div><div className="setting"><span>Embedding model</span><b>{data?.embedding_model || 'nomic-embed-text'}</b></div><div className="setting"><span>Vector database</span><b>FAISS CPU · local disk</b></div><div className="setting"><span>Offline operation</span><b className="green-text">Enabled</b></div>{data?.fallback_active && <div className="fallback-notice settings-fallback"><AlertCircle size={16} /><span><b>Fallback model is active.</b> {data.fallback_reason}</span></div>}</div>
    <div className="card"><h3>Retrieval preferences</h3><p className="muted">Choose how many local document passages are considered for each answer.</p><div className="setting"><span>Chunk size</span><b>{data?.chunk_size || 800} characters</b></div><div className="setting"><span>Chunk overlap</span><b>{data?.chunk_overlap || 150} characters</b></div><label className="setting topk"><span>Retrieval Top-K</span><select value={topK} onChange={event => setTopK(Number(event.target.value))}>{[1, 3, 5, 8, 10, 15, 20].map(value => <option key={value} value={value}>{value}</option>)}</select></label><button className="secondary save" onClick={save}>{saved ? 'Saved' : 'Save setting'}</button>{data?.error && <div className="panel-error">{data.error}</div>}<div className="offline-box"><WifiOff size={17} /><div><b>Offline and private</b><span>Uploads, embeddings, retrieval, and answer generation stay on this device.</span></div></div></div>
  </div><div className="disclaimer card"><ShieldCheck size={19} /><span>{disclaimer}</span></div></section>;
}

export default App;
