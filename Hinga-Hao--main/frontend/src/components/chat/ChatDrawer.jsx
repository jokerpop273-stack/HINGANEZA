import { useEffect, useRef, useState } from 'react';
import { Bot, Loader2, RefreshCw, Send, X } from 'lucide-react';
import { getErrorMessage, sendChatMessage } from '../../services/api';

const SUGGESTIONS = [
  'When should I plant?',
  'Which fertilizer do I need?',
  'How do I protect against pests?',
  'How can I save water?',
];

const GREETING = {
  id: 0,
  role: 'assistant',
  text: 'Muraho! I am EjoChat, your agronomy assistant. Select a parcel on the map for tailored advice, or ask a general question.',
  recommendations: [],
};

export default function ChatDrawer({ open, onClose, parcel }) {
  const [messages, setMessages] = useState([GREETING]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const lastText = useRef('');
  const nextId = useRef(1);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending, error]);

  const ask = async (text) => {
    setSending(true);
    setError(null);
    lastText.current = text;
    try {
      const res = await sendChatMessage({ message: text, parcel_id: parcel?.id ?? null });
      setMessages((prev) => [
        ...prev,
        {
          id: nextId.current++,
          role: 'assistant',
          text: res.reply,
          recommendations: res.recommendations,
        },
      ]);
    } catch (e) {
      setError(getErrorMessage(e));
    } finally {
      setSending(false);
    }
  };

  const submit = (text) => {
    const trimmed = text.trim();
    if (!trimmed || sending) return;
    setMessages((prev) => [
      ...prev,
      { id: nextId.current++, role: 'user', text: trimmed, recommendations: [] },
    ]);
    setInput('');
    ask(trimmed);
  };

  return (
    <aside className={`chat-drawer ${open ? 'open' : ''}`} aria-hidden={!open} aria-label="EjoChat">
      <header className="chat-header">
        <div>
          <h2>
            <Bot size={18} /> EjoChat
          </h2>
          <small>{parcel ? `Parcel: ${parcel.name} (${parcel.crop})` : 'No parcel selected'}</small>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Close chat">
          <X size={18} />
        </button>
      </header>

      <div className="chat-messages">
        {messages.map((m) => (
          <div key={m.id} className={`msg msg-${m.role}`}>
            {m.text}
            {m.recommendations.length > 0 && (
              <ul className="recs">
                {m.recommendations.map((r, i) => (
                  <li key={i} className={`rec rec-${r.priority}`}>
                    <strong>{r.title}</strong>
                    <span>{r.detail}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}

        {sending && (
          <div className="msg msg-assistant">
            <Loader2 size={14} className="spin" /> Thinking…
          </div>
        )}

        {error && (
          <div className="msg msg-error" role="alert">
            {error}
            <button type="button" className="btn btn-ghost" onClick={() => ask(lastText.current)}>
              <RefreshCw size={14} /> Retry
            </button>
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="chips">
        {SUGGESTIONS.map((s) => (
          <button key={s} type="button" className="chip" onClick={() => submit(s)} disabled={sending}>
            {s}
          </button>
        ))}
      </div>

      <form
        className="chat-form"
        onSubmit={(e) => {
          e.preventDefault();
          submit(input);
        }}
      >
        <input
          type="text"
          value={input}
          maxLength={1000}
          placeholder="Ask about your crops…"
          onChange={(e) => setInput(e.target.value)}
          disabled={sending}
        />
        <button type="submit" className="btn btn-primary" disabled={sending || !input.trim()} aria-label="Send">
          <Send size={16} />
        </button>
      </form>
    </aside>
  );
}