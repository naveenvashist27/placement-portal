import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Maximize2, Minimize2, RotateCcw, SendHorizontal, Sparkles, X } from 'lucide-react'
import api from '../services/api'
import './assistant.css'

const STORE = 'assistant_history_v1'
const SUGGESTIONS = [
  'Which application forms are open right now?',
  'Which deadlines are approaching this week?',
  'What is my application status?',
  'Which companies hire for Python or AI/ML roles?',
  'What is the average package?',
  'Show the latest placement announcements',
]

// Minimal, safe markdown: **bold**, _italic_, "- " bullets. Text is rendered as React nodes, never as HTML.
function inline(text) {
  return text.split(/(\*\*[^*]+\*\*|_[^_]+_)/g).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={i}>{part.slice(2, -2)}</strong>
    if (part.startsWith('_') && part.endsWith('_') && part.length > 2) return <em key={i}>{part.slice(1, -1)}</em>
    return part
  })
}

function Markdown({ text }) {
  const blocks = []
  let list = null
  text.split('\n').forEach((line, i) => {
    const m = line.match(/^\s*[-*]\s+(.*)/)
    if (m) {
      if (!list) blocks.push((list = { type: 'ul', items: [] }))
      list.items.push(m[1])
    } else {
      list = null
      if (line.trim()) blocks.push({ type: 'p', text: line, key: i })
    }
  })
  return blocks.map((b, i) =>
    b.type === 'ul' ? (
      <ul key={i}>{b.items.map((it, j) => <li key={j}>{inline(it)}</li>)}</ul>
    ) : (
      <p key={i}>{inline(b.text)}</p>
    ),
  )
}

function Orb({ thinking }) {
  return (
    <span className={`pa-orb ${thinking ? 'is-thinking' : ''}`} aria-hidden="true">
      <span className="pa-orb-core" />
      <span className="pa-orb-ring" />
    </span>
  )
}

export default function AssistantWidget() {
  const [open, setOpen] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [messages, setMessages] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem(STORE)) || []
    } catch {
      return []
    }
  })
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [mode, setMode] = useState(null)
  const scroller = useRef(null)
  const inputRef = useRef(null)

  useEffect(() => {
    sessionStorage.setItem(STORE, JSON.stringify(messages.slice(-30)))
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' })
  }, [messages, busy])

  useEffect(() => {
    if (!open) return
    inputRef.current?.focus()
    if (mode === null) api.get('/api/assistant/status').then((r) => setMode(r.data.mode)).catch(() => setMode('rules'))
    const onKey = (e) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, mode])

  async function send(text) {
    const q = (text ?? input).trim()
    if (!q || busy) return
    const next = [...messages, { role: 'user', content: q }]
    setMessages(next)
    setInput('')
    setBusy(true)
    try {
      const { data } = await api.post('/api/assistant/chat', {
        messages: next.slice(-10).map(({ role, content }) => ({ role, content: content.slice(0, 2000) })),
      })
      setMessages([...next, { role: 'assistant', content: data.answer, sources: data.sources }])
    } catch (err) {
      const detail = err.response?.status === 429 ? 'You are asking very fast. Please wait a minute.' : 'I could not reach the placement records just now. Please try again.'
      setMessages([...next, { role: 'assistant', content: detail, error: true }])
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <button
        type="button"
        className={`pa-fab ${open ? 'is-hidden' : ''}`}
        onClick={() => setOpen(true)}
        aria-label="Open AI Placement Assistant"
      >
        <Orb />
        <span className="pa-fab-label">Ask AI</span>
      </button>

      <section
        className={`pa-panel ${open ? 'is-open' : ''} ${expanded ? 'is-expanded' : ''}`}
        role="dialog"
        aria-label="AI Placement Assistant"
        aria-hidden={!open}
      >
        <header className="pa-head">
          <Orb thinking={busy} />
          <div className="pa-title">
            <strong>Placement Assistant</strong>
            <span>{busy ? 'Looking through portal records…' : mode === 'llm' ? 'AI · answers from live portal data' : 'Answers from live portal data'}</span>
          </div>
          <div className="pa-actions">
            {messages.length > 0 && (
              <button type="button" onClick={() => setMessages([])} aria-label="Clear conversation" title="Clear conversation">
                <RotateCcw size={16} />
              </button>
            )}
            <button type="button" onClick={() => setExpanded((v) => !v)} aria-label={expanded ? 'Minimise' : 'Expand'} title={expanded ? 'Minimise' : 'Expand'}>
              {expanded ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
            </button>
            <button type="button" onClick={() => setOpen(false)} aria-label="Close assistant" title="Close">
              <X size={16} />
            </button>
          </div>
        </header>

        <div className="pa-body" ref={scroller}>
          {messages.length === 0 && (
            <div className="pa-welcome">
              <Sparkles size={22} />
              <h3>Ask about drives, deadlines and your applications</h3>
              <p>Every answer comes from the portal's own records, with links to where it came from.</p>
              <div className="pa-chips">
                {SUGGESTIONS.map((s) => (
                  <button key={s} type="button" onClick={() => send(s)}>{s}</button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`pa-msg pa-${m.role} ${m.error ? 'is-error' : ''}`}>
              <div className="pa-bubble">
                {m.role === 'assistant' ? <Markdown text={m.content} /> : m.content}
              </div>
              {m.sources?.length > 0 && (
                <div className="pa-sources">
                  <span>Sources</span>
                  {m.sources.map((s) => (
                    <Link key={`${s.type}-${s.id}-${s.label}`} to={s.path} onClick={() => !expanded && setOpen(false)}>
                      {s.label}
                    </Link>
                  ))}
                </div>
              )}
            </div>
          ))}
          {busy && (
            <div className="pa-msg pa-assistant">
              <div className="pa-bubble pa-typing" aria-label="Assistant is typing"><i /><i /><i /></div>
            </div>
          )}
        </div>

        <form
          className="pa-input"
          onSubmit={(e) => {
            e.preventDefault()
            send()
          }}
        >
          <input
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            maxLength={2000}
            placeholder="Am I eligible for…, when is the deadline for…"
            aria-label="Your question"
          />
          <button type="submit" disabled={!input.trim() || busy} aria-label="Send">
            <SendHorizontal size={18} />
          </button>
        </form>
      </section>
    </>
  )
}
