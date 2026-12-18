import { useEffect, useRef, useState } from 'react'

// ── Types ──────────────────────────────────────────────────────────────────────
interface Citation {
  chunkId: string
  documentId: string
  filename: string
  score: number
  text: string
  chunkIndex: number
  pageNumber?: number
  sectionHeading?: string
}

interface Message {
  role: 'user' | 'assistant'
  content: string
  streaming?: boolean
  citations?: Citation[]
}

interface HealthStatus {
  status: string
  services: { ollama: boolean; qdrant: boolean }
}

interface DocumentMeta {
  id: string
  filename: string
  originalName: string
  mimetype: string
  size: number
  status: 'uploaded' | 'parsing' | 'parsed' | 'chunked' | 'embedding' | 'indexed' | 'failed'
  uploadedAt: string
  pageCount?: number
  characterCount?: number
  chunkCount?: number
  error?: string
}

const SUGGESTIONS = [
  { icon: '📄', text: 'What is a contract and what makes it legally binding?' },
  { icon: '🏠', text: 'What is the difference between a lease and a licence?' },
  { icon: '⚖️', text: 'What are the four elements of negligence?' },
  { icon: '🌍', text: 'What is a force majeure clause and when does it apply?' },
]

export default function App() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [health, setHealth] = useState<HealthStatus | null>(null)
  
  // Session Memory state (Phase 12)
  const [sessionId, setSessionId] = useState<string>(() => {
    let sid = localStorage.getItem('legal_assistant_session_id')
    if (!sid) {
      sid = 'session_' + Math.random().toString(36).substring(2, 11) + '_' + Date.now()
      localStorage.setItem('legal_assistant_session_id', sid)
    }
    return sid
  })

  // Document state
  const [documents, setDocuments] = useState<DocumentMeta[]>([])
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState<{ filename: string; percent: number; size: number } | null>(null)
  const [dragActive, setDragActive] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const messagesEndRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const eventSourceRef = useRef<EventSource | null>(null)
  const activeRequestIdRef = useRef<string | null>(null)

  // Helper for processing status stage % and labels
  const getStatusProgress = (status: DocumentMeta['status']): { percent: number; label: string; color: string } => {
    switch (status) {
      case 'uploaded':
        return { percent: 15, label: 'Uploaded to server', color: '#6366f1' }
      case 'parsing':
        return { percent: 35, label: 'Parsing PDF text...', color: '#a855f7' }
      case 'parsed':
        return { percent: 50, label: 'Text extracted', color: '#06b6d4' }
      case 'chunked':
        return { percent: 70, label: 'Semantic chunking...', color: '#3b82f6' }
      case 'embedding':
        return { percent: 85, label: 'Generating 768D embeddings...', color: '#eab308' }
      case 'indexed':
        return { percent: 100, label: 'Indexed in Qdrant', color: '#22c55e' }
      case 'failed':
        return { percent: 100, label: 'Processing failed', color: '#ef4444' }
      default:
        return { percent: 0, label: 'Pending', color: '#64748b' }
    }
  }

  // Fetch health check & documents on mount
  useEffect(() => {
    fetch('/api/health')
      .then((r) => r.json())
      .then(setHealth)
      .catch(() =>
        setHealth({ status: 'error', services: { ollama: false, qdrant: false } }),
      )

    fetchDocuments()
  }, [])

  // Auto-poll documents list while any document is in non-terminal state
  useEffect(() => {
    const hasPendingDocs = documents.some(
      (doc) => doc.status !== 'indexed' && doc.status !== 'failed',
    )

    if (!hasPendingDocs) return

    const interval = setInterval(() => {
      fetchDocuments()
    }, 1000)

    return () => clearInterval(interval)
  }, [documents])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const handleClearHistory = async () => {
    try {
      await fetch(`/api/chat/sessions/${sessionId}`, { method: 'DELETE' })
      setMessages([])
      const newSid = 'session_' + Math.random().toString(36).substring(2, 11) + '_' + Date.now()
      localStorage.setItem('legal_assistant_session_id', newSid)
      setSessionId(newSid)
    } catch (err) {
      console.error('Failed to clear session history', err)
    }
  }

  const fetchDocuments = async () => {
    try {
      const res = await fetch('/api/documents')
      if (res.ok) {
        const data = await res.json()
        const docs = Array.isArray(data) ? data : (data.documents || [])
        setDocuments(docs)
      }
    } catch (err) {
      console.error('Failed to fetch documents:', err)
    }
  }

  const handleFileUpload = (files: FileList | null) => {
    if (!files || files.length === 0) return
    const file = files[0]

    // Validate size (50MB)
    if (file.size > 50 * 1024 * 1024) {
      alert('File size exceeds 50MB limit.')
      return
    }

    const formData = new FormData()
    formData.append('file', file)

    setUploading(true)
    setUploadProgress({ filename: file.name, percent: 0, size: file.size })

    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/documents/upload', true)

    // Real-time network upload progress
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        const percent = Math.round((event.loaded / event.total) * 100)
        setUploadProgress({ filename: file.name, percent, size: file.size })
      }
    }

    xhr.onload = async () => {
      setUploading(false)
      setUploadProgress(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
      if (xhr.status >= 200 && xhr.status < 300) {
        await fetchDocuments()
      } else {
        try {
          const errData = JSON.parse(xhr.responseText)
          alert(errData.message || 'Upload failed.')
        } catch {
          alert('Upload failed with status ' + xhr.status)
        }
      }
    }

    xhr.onerror = () => {
      setUploading(false)
      setUploadProgress(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
      alert('Network error occurred during file upload.')
    }

    xhr.send(formData)
  }

  const handleDeleteDocument = async (id: string) => {
    if (!confirm('Are you sure you want to remove this document?')) return
    try {
      const res = await fetch(`/api/documents/${id}`, { method: 'DELETE' })
      if (res.ok) {
        setDocuments((prev) => prev.filter((doc) => doc.id !== id))
      }
    } catch (err) {
      console.error('Failed to delete document:', err)
    }
  }

  const handleInput = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInput(e.target.value)
    const el = e.target
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 140) + 'px'
  }

  const stopStreaming = () => {
    const reqId = activeRequestIdRef.current
    activeRequestIdRef.current = null

    if (eventSourceRef.current) {
      eventSourceRef.current.close()
      eventSourceRef.current = null
    }

    if (reqId) {
      fetch(`/api/chat/cancel/${encodeURIComponent(reqId)}`, {
        method: 'POST',
      }).catch(() => {})
    }

    setMessages((prev) =>
      prev.map((m, i) =>
        i === prev.length - 1 && m.role === 'assistant'
          ? {
              ...m,
              content: m.content ? `${m.content}\n\n⏹️ *(Stopped)*` : '⏹️ Request cancelled.',
              streaming: false,
            }
          : m,
      ),
    )
    setLoading(false)
  }

  useEffect(() => {
    return () => {
      eventSourceRef.current?.close()
    }
  }, [])

  useEffect(() => {
    if (!loading) return
    const onEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        stopStreaming()
      }
    }
    window.addEventListener('keydown', onEsc)
    return () => window.removeEventListener('keydown', onEsc)
  }, [loading])

  const sendMessage = async (text?: string) => {
    const content = (text ?? input).trim()
    if (!content || loading) return

    eventSourceRef.current?.close()

    const requestId = `req-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    activeRequestIdRef.current = requestId

    setMessages((prev) => [
      ...prev,
      { role: 'user', content },
      { role: 'assistant', content: '', streaming: true },
    ])
    setInput('')
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
    setLoading(true)

    const url = `/api/chat/rag/stream?message=${encodeURIComponent(content)}&sessionId=${encodeURIComponent(sessionId)}&requestId=${encodeURIComponent(requestId)}`

    const es = new EventSource(url)
    eventSourceRef.current = es

    es.onmessage = (event: MessageEvent<string>) => {
      if (event.data === '[DONE]') {
        setMessages((prev) =>
          prev.map((m, i) =>
            i === prev.length - 1 ? { ...m, streaming: false } : m,
          ),
        )
        es.close()
        eventSourceRef.current = null
        activeRequestIdRef.current = null
        setLoading(false)
        return
      }

      let token = ''
      try {
        const parsed = JSON.parse(event.data) as { token?: string; citations?: Citation[] }
        if (parsed.citations) {
          setMessages((prev) => {
            const updated = [...prev]
            const last = updated[updated.length - 1]
            if (last.role === 'assistant') {
              updated[updated.length - 1] = {
                ...last,
                citations: parsed.citations,
              }
            }
            return updated
          })
          return
        }
        if (parsed.token) {
          token = parsed.token
        }
      } catch {
        return
      }

      setMessages((prev) => {
        const updated = [...prev]
        const last = updated[updated.length - 1]
        if (last.role === 'assistant') {
          updated[updated.length - 1] = {
            ...last,
            content: last.content + token,
          }
        }
        return updated
      })
    }

    es.onerror = () => {
      if (activeRequestIdRef.current === null) return
      setMessages((prev) =>
        prev.map((m, i) =>
          i === prev.length - 1
            ? { ...m, content: m.content || '⚠️ Stream interrupted.', streaming: false }
            : m,
        ),
      )
      es.close()
      eventSourceRef.current = null
      activeRequestIdRef.current = null
      setLoading(false)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  const formatFileSize = (bytes: number) => {
    if (bytes < 1024) return bytes + ' B'
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
  }

  const canSend = input.trim().length > 0 && !loading

  return (
    <div className="app-shell">
      {/* ── Navbar ─────────────────────────────────────────────────────────── */}
      <nav className="navbar">
        <div className="navbar-brand">
          <div className="navbar-logo">⚖️</div>
          <div>
            <span className="navbar-title">Legal Research Assistant</span>
            <span className="navbar-phase">Phase 18 · Production Hardened 🚀</span>
          </div>

          <button
            className={`btn-sidebar-toggle ${sidebarOpen ? 'active' : ''}`}
            onClick={() => setSidebarOpen(!sidebarOpen)}
            title="Toggle Documents Drawer"
          >
            📁 Documents
            <span className="doc-count-badge">{documents.length}</span>
          </button>
        </div>

        <div className="navbar-status">
          <button
            onClick={handleClearHistory}
            className="btn-clear-session"
            title="Clear Chat Session Memory"
          >
            🧹 Clear Session
          </button>

          <div className="status-indicator">
            <span
              className={`status-dot ${
                health?.status === 'ok' ? 'healthy' : 'unhealthy'
              }`}
            />
            <span className="status-text">
              {health?.status === 'ok' ? 'Connected' : 'Connecting…'}
            </span>
          </div>

          <div className="models-info">
            <span className="model-chip">llama3.2</span>
            <span className="model-chip">nomic-embed-text</span>
          </div>
        </div>
      </nav>

      {/* ── Main Layout (Sidebar + Chat Content) ────────────────────────────── */}
      <div className="main-layout">
        {/* Sidebar */}
        <aside className={`sidebar ${sidebarOpen ? 'open' : 'closed'}`}>
          <div className="sidebar-header">
            <span className="sidebar-title">📑 Uploaded Documents</span>
          </div>

          <div className="sidebar-body">
            {/* Drag and Drop Zone */}
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.txt,.md,.markdown"
              style={{ display: 'none' }}
              onChange={(e) => handleFileUpload(e.target.files)}
            />
            <div
              className={`dropzone ${dragActive ? 'dragging' : ''}`}
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault()
                setDragActive(true)
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault()
                setDragActive(false)
                handleFileUpload(e.dataTransfer.files)
              }}
            >
              <div className="dropzone-icon">{uploading ? '⏳' : '📤'}</div>
              <div className="dropzone-text">
                {uploading ? 'Uploading document...' : 'Upload Legal Document'}
              </div>
              <div className="dropzone-subtext">
                Drag & drop or click to browse (PDF, TXT, MD up to 50MB)
              </div>
            </div>

            {/* Upload Progress Bar (Network upload stage) */}
            {uploadProgress && (
              <div className="upload-progress-card">
                <div className="upload-progress-header">
                  <span className="upload-progress-title" title={uploadProgress.filename}>
                    📄 {uploadProgress.filename}
                  </span>
                  <span className="upload-progress-percent">{uploadProgress.percent}%</span>
                </div>
                <div className="progress-track">
                  <div
                    className="progress-fill"
                    style={{ width: `${uploadProgress.percent}%` }}
                  />
                </div>
                <div style={{ fontSize: 10.5, color: 'var(--text-3)', display: 'flex', justifyContent: 'space-between' }}>
                  <span>Uploading to server...</span>
                  <span>{formatFileSize(uploadProgress.size)}</span>
                </div>
              </div>
            )}

            {/* Document List */}
            <div className="doc-list">
              {documents.length === 0 ? (
                <p style={{ fontSize: 12, color: 'var(--text-3)', textAlign: 'center', padding: '16px 0' }}>
                  No documents uploaded yet.
                </p>
              ) : (
                documents.map((doc) => {
                  const statusInfo = getStatusProgress(doc.status)
                  const isProcessing = doc.status !== 'indexed' && doc.status !== 'failed'

                  return (
                    <div key={doc.id} className="doc-card">
                      <div className="doc-info" style={{ width: '100%' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                          <div className="doc-name" title={doc.originalName} style={{ flex: 1 }}>
                            {doc.originalName}
                          </div>
                          <button
                            className="btn-delete-doc"
                            onClick={() => handleDeleteDocument(doc.id)}
                            title="Delete document"
                          >
                            🗑️
                          </button>
                        </div>

                        <div className="doc-meta">
                          <span>{formatFileSize(doc.size)}</span>
                          <span>·</span>
                          <span className={`doc-status-badge ${doc.status}`}>
                            {doc.status === 'indexed' ? '✓ INDEXED' : doc.status}
                          </span>
                          {doc.pageCount && doc.pageCount > 1 && (
                            <span>({doc.pageCount} pgs)</span>
                          )}
                          {doc.chunkCount && doc.chunkCount > 0 && (
                            <span>({doc.chunkCount} chunks)</span>
                          )}
                        </div>

                        {/* Processing Pipeline Progress Bar */}
                        {isProcessing && (
                          <div className="doc-card-progress">
                            <div className="doc-progress-label">
                              <span>{statusInfo.label}</span>
                              <span style={{ color: statusInfo.color }}>{statusInfo.percent}%</span>
                            </div>
                            <div className="progress-track">
                              <div
                                className="progress-fill processing"
                                style={{
                                  width: `${statusInfo.percent}%`,
                                  background: statusInfo.color,
                                }}
                              />
                            </div>
                          </div>
                        )}

                        {/* Failed error display */}
                        {doc.status === 'failed' && doc.error && (
                          <div style={{ fontSize: 11, color: '#f87171', marginTop: 4 }}>
                            ⚠️ {doc.error}
                          </div>
                        )}
                      </div>
                    </div>
                  )
                })
              )}
            </div>
          </div>
        </aside>

        {/* Center Content Area */}
        <div className="content-area">
          {/* Messages Pane */}
          <div className="messages-pane">
            <div className="messages-inner">
              {messages.length === 0 ? (
                <EmptyState onSuggest={sendMessage} />
              ) : (
                <>
                  <div className="session-divider">Today's session</div>
                  {messages.map((msg, i) => (
                    <MessageRow key={i} message={msg} />
                  ))}
                </>
              )}

              {loading && messages[messages.length - 1]?.content === '' && (
                <div style={{ marginLeft: 48 }}>
                  <div className="thinking" style={{ padding: '4px 0' }}>
                    <span className="thinking-dot" />
                    <span className="thinking-dot" />
                    <span className="thinking-dot" />
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          </div>

          {/* Input Area */}
          <div className="input-area">
            <div className="input-wrap">
              <div className="input-box">
                <textarea
                  ref={textareaRef}
                  rows={1}
                  value={input}
                  onChange={handleInput}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask a legal question… (Enter to send)"
                  className="input-textarea"
                  disabled={loading}
                />
                {loading ? (
                  <button
                    className="stop-btn"
                    onClick={stopStreaming}
                    title="Stop generating (Esc)"
                    type="button"
                  >
                    ■
                  </button>
                ) : (
                  <button
                    className="send-btn"
                    onClick={() => sendMessage()}
                    disabled={!canSend}
                    title="Send message"
                    type="button"
                  >
                    ↑
                  </button>
                )}
              </div>
              <div className="input-footer">
                <span className="model-badge">llama3.2</span>
                <span className="dot-sep">·</span>
                <span>Streaming via SSE</span>
                <span className="dot-sep">·</span>
                <span>No data leaves your machine</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

function MessageRow({ message }: { message: Message }) {
  const isUser = message.role === 'user'
  const [showCitations, setShowCitations] = useState(true)

  return (
    <div className={`message-row ${isUser ? 'user' : ''}`}>
      <div className={`avatar ${isUser ? 'user' : 'ai'}`}>
        {isUser ? 'You' : '⚖️'}
      </div>
      <div className={`bubble ${isUser ? 'user' : 'ai'}`}>
        <div style={{ whiteSpace: 'pre-wrap' }}>{message.content}</div>
        {message.streaming && message.content && (
          <span className="streaming-cursor">▍</span>
        )}

        {message.citations && message.citations.length > 0 && (
          <div className="citations-container" style={{ marginTop: 14, paddingTop: 10, borderTop: '1px solid rgba(255, 255, 255, 0.12)' }}>
            <button
              onClick={() => setShowCitations(!showCitations)}
              style={{
                background: 'rgba(255, 255, 255, 0.05)',
                border: '1px solid rgba(255, 255, 255, 0.12)',
                borderRadius: 6,
                padding: '4px 10px',
                color: '#94a3b8',
                fontSize: 12,
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                fontWeight: 500,
              }}
            >
              📚 {message.citations.length} Grounded Source Citations {showCitations ? '▲' : '▼'}
            </button>

            {showCitations && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 10 }}>
                {message.citations.map((c, idx) => (
                  <div
                    key={c.chunkId || idx}
                    style={{
                      background: 'rgba(15, 23, 42, 0.6)',
                      border: '1px solid rgba(51, 65, 85, 0.6)',
                      borderRadius: 6,
                      padding: 10,
                      fontSize: 12,
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 600, color: '#38bdf8', gap: 8, flexWrap: 'wrap' }}>
                      <span>
                        📄 {c.filename}
                        {c.pageNumber != null ? ` • Page ${c.pageNumber}` : ''}
                        {c.sectionHeading ? ` • ${c.sectionHeading}` : ''}
                      </span>
                      <span style={{ color: '#4ade80' }}>{c.score}% match</span>
                    </div>
                    <div style={{ marginTop: 6, color: '#cbd5e1', fontSize: 11, fontStyle: 'italic', lineHeight: 1.45 }}>
                      "{c.text.length > 200 ? c.text.substring(0, 200) + '...' : c.text}"
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

function EmptyState({ onSuggest }: { onSuggest: (text: string) => void }) {
  return (
    <div className="empty-state">
      <div className="empty-icon">⚖️</div>
      <div>
        <h1 className="empty-title">Legal Research Assistant</h1>
        <p className="empty-subtitle" style={{ marginTop: 8 }}>
          Ask any legal question in plain English or upload legal documents in the sidebar.
        </p>
      </div>
      <div className="suggestions-grid">
        {SUGGESTIONS.map((s) => (
          <button
            key={s.text}
            className="suggestion-chip"
            onClick={() => onSuggest(s.text)}
          >
            <span style={{ marginRight: 6 }}>{s.icon}</span>
            {s.text}
          </button>
        ))}
      </div>
    </div>
  )
}
