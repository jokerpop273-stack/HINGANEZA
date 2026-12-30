import { useEffect, useState } from 'react';
import { Loader2, Phone, RefreshCw, Send } from 'lucide-react';
import { fetchCaseImageUrl, fetchQueue, isCancel, respondToCase } from '../../services/api';
import { errorText } from './errors';
import { CROP_LABELS, STR } from './strings';

function CaseImage({ id, lang }) {
  const t = STR[lang];
  const [url, setUrl] = useState(null);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let objectUrl = null;
    fetchCaseImageUrl(id, controller.signal)
      .then((u) => {
        objectUrl = u;
        setUrl(u);
      })
      .catch((e) => {
        if (!isCancel(e)) setGone(true);
      });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id]);

  if (gone) return <p className="doc-muted">{t.photoGone}</p>;
  if (!url) return <Loader2 size={16} className="spin" />;
  return <img src={url} alt="" />;
}

function QueueCase({ item, lang, onChanged }) {
  const t = STR[lang];
  const [message, setMessage] = useState('');
  const [decision, setDecision] = useState('advised');
  const [confirmed, setConfirmed] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const d = item.diagnosis;
  const replied = item.status === 'responded';

  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      onChanged(
        await respondToCase(item.id, {
          message: message.trim(),
          decision,
          confirmed_label: confirmed.trim() || null,
        })
      );
    } catch (e) {
      setError(errorText(e, t));
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="doc-case">
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
        <strong>{CROP_LABELS[item.crop]?.[lang] ?? item.crop}</strong>
        {item.escalation.priority === 'high' && <span className="doc-pill urgent">{t.urgent}</span>}
      </div>
      <small>
        {new Date(item.created_at).toLocaleString(lang === 'rw' ? 'rw-RW' : 'en-GB')} · {t.location}:{' '}
        {item.location ? `${item.location.district}/${item.location.sector}` : '—'}
      </small>

      {item.has_image ? <CaseImage id={item.id} lang={lang} /> : <p className="doc-muted">{t.photoGone}</p>}

      <p>
        <Phone size={14} /> {t.phone}: <a href={`tel:${item.farmer_phone}`}>{item.farmer_phone}</a>
      </p>

      <div>
        <strong>{t.aiGuess}:</strong>{' '}
        {d ? `${d.name[lang]} (${Math.round(d.confidence * 100)}%)` : t.noDiagnosis}
        {item.predictions.length > 0 && (
          <ul className="doc-muted" style={{ margin: '4px 0 0', paddingLeft: 18 }}>
            {item.predictions.map((p) => (
              <li key={p.label}>
                {p.label} ({Math.round(p.score * 100)}%)
              </li>
            ))}
          </ul>
        )}
      </div>

      <div>
        <strong>{t.whyTitle}:</strong>
        <ul className="doc-muted" style={{ margin: '4px 0 0', paddingLeft: 18 }}>
          {item.escalation.reasons.map((r) => (
            <li key={r.code}>{r.text[lang]}</li>
          ))}
        </ul>
      </div>

      {replied ? (
        <div className="doc-reply">
          <strong>{t.expertReply}</strong>
          <p>{item.escalation.response?.message}</p>
        </div>
      ) : (
        <div className="doc-stack">
          <label className="doc-field">
            {t.replyLabel}
            <textarea rows={4} maxLength={600} value={message} onChange={(e) => setMessage(e.target.value)} />
          </label>
          <label className="doc-field">
            {t.decisionLabel}
            <select value={decision} onChange={(e) => setDecision(e.target.value)}>
              {Object.entries(t.decisions).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="doc-field">
            {t.confirmedLabel}
            <input type="text" maxLength={80} value={confirmed} onChange={(e) => setConfirmed(e.target.value)} />
          </label>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <button
            type="button"
            className="btn btn-primary doc-btn"
            disabled={busy || message.trim().length < 3}
            onClick={send}
          >
            {busy ? <Loader2 size={14} className="spin" /> : <Send size={14} />} {t.sendReply}
          </button>
        </div>
      )}
    </article>
  );
}

export default function AgronomistQueue({ lang }) {
  const t = STR[lang];
  const [status, setStatus] = useState('escalated');
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchQueue({ status }, controller.signal)
      .then((data) => {
        setItems(data);
        setLoading(false);
      })
      .catch((e) => {
        if (isCancel(e)) return;
        setError(errorText(e, t));
        setLoading(false);
      });
    return () => controller.abort();
  }, [status, tick, t]);

  const update = (c) => setItems((prev) => prev.map((x) => (x.id === c.id ? c : x)));
  const visible = items.filter((i) => i.status === status);

  return (
    <div className="doc-stack">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
        <h3 style={{ margin: 0, fontSize: '1rem' }}>{t.queueTitle}</h3>
        <button type="button" className="icon-btn" aria-label={t.refresh} onClick={() => setTick((n) => n + 1)}>
          <RefreshCw size={16} />
        </button>
      </div>
      <button
        type="button"
        className="btn btn-ghost"
        onClick={() => setStatus(status === 'escalated' ? 'responded' : 'escalated')}
      >
        {status === 'escalated' ? t.showReplied : t.showOpen}
      </button>

      {loading && (
        <p className="doc-muted">
          <Loader2 size={14} className="spin" /> {t.loading}
        </p>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {!loading && !error && visible.length === 0 && <p className="doc-muted">{t.queueEmpty}</p>}
      {visible.map((item) => (
        <QueueCase key={item.id} item={item} lang={lang} onChanged={update} />
      ))}
    </div>
  );
}