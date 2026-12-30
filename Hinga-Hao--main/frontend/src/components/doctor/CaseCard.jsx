import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Loader2, UserCheck, Users } from 'lucide-react';
import { escalateCase, sendOutcome } from '../../services/api';
import { errorText } from './errors';
import { OUTCOMES, STR } from './strings';

function Section({ title, items, lang }) {
  if (!items?.length) return null;
  return (
    <section className="doc-section">
      <h4>{title}</h4>
      <ul>
        {items.map((x, i) => (
          <li key={i}>{x[lang]}</li>
        ))}
      </ul>
    </section>
  );
}

function OutcomeForm({ c, lang, config, onUpdated }) {
  const t = STR[lang];
  const [outcome, setOutcome] = useState('');
  const [actions, setActions] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  if (c.outcome) {
    return (
      <p className="doc-thanks">
        <CheckCircle2 size={16} /> {t.thanks}
      </p>
    );
  }

  const toggle = (tag) =>
    setActions((prev) => (prev.includes(tag) ? prev.filter((x) => x !== tag) : [...prev, tag]));

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      onUpdated(await sendOutcome(c.id, outcome, actions));
    } catch (e) {
      setError(errorText(e, t));
    } finally {
      setBusy(false);
    }
  };

  const showActions = outcome === 'resolved' || outcome === 'improved';

  return (
    <div className="doc-outcome">
      <h4>{t.outcomeTitle}</h4>
      {OUTCOMES.map((o) => (
        <label key={o} className="doc-radio">
          <input type="radio" name={`outcome-${c.id}`} checked={outcome === o} onChange={() => setOutcome(o)} />
          {t.outcomes[o]}
        </label>
      ))}
      {showActions && (
        <>
          <h4>{t.actionsTitle}</h4>
          {(config?.actions ?? []).map((a) => (
            <label key={a.tag} className="doc-radio">
              <input type="checkbox" checked={actions.includes(a.tag)} onChange={() => toggle(a.tag)} />
              {a.label[lang]}
            </label>
          ))}
        </>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <button type="button" className="btn btn-primary doc-btn" disabled={!outcome || busy} onClick={save}>
        {busy && <Loader2 size={14} className="spin" />} {t.save}
      </button>
    </div>
  );
}

export default function CaseCard({ c, lang, config, onUpdated }) {
  const t = STR[lang];
  const d = c.diagnosis;
  const a = c.advice;
  const esc = c.escalation;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const askExpert = async () => {
    setBusy(true);
    setError(null);
    try {
      onUpdated(await escalateCase(c.id));
    } catch (e) {
      setError(errorText(e, t));
    } finally {
      setBusy(false);
    }
  };

  const tone = !d ? 'none' : d.healthy ? 'ok' : d.critical ? 'crit' : 'warn';
  const reply = esc.response;

  return (
    <div className="doc-card">
      {c.engine.is_mock && <p className="doc-warn">{t.simulated}</p>}

      <header className={`doc-head ${tone}`}>
        <strong>{d ? d.name[lang] : t.noDiagnosis}</strong>
        {d && <span>{t.confidence(Math.round(d.confidence * 100))}</span>}
      </header>

      {d?.tentative && <p className="doc-warn">{t.tentative}</p>}
      {d?.symptoms && !d.healthy && (
        <p>
          <b>{t.symptoms}:</b> {d.symptoms[lang]}
        </p>
      )}

      <p>{a.summary[lang]}</p>
      <Section title={t.nowTitle} items={a.immediate} lang={lang} />
      <Section title={t.treatTitle} items={a.treatment} lang={lang} />
      <Section title={t.preventTitle} items={a.prevention} lang={lang} />
      {a.source === 'ai_unreviewed' && <p className="doc-warn">{t.aiUnreviewed}</p>}
      <p className="doc-muted">{a.disclaimer[lang]}</p>

      {c.peers && (
        <div className="doc-peer">
          <Users size={18} />
          <p>{c.peers.message[lang]}</p>
        </div>
      )}

      {esc.escalated ? (
        <div className="doc-esc">
          <strong>
            <UserCheck size={16} /> {t.escalatedTitle}
          </strong>
          <p>{esc.message?.[lang]}</p>
          {esc.reasons.length > 0 && (
            <>
              <small>{t.whyTitle}:</small>
              <ul>
                {esc.reasons.map((r) => (
                  <li key={r.code}>{r.text[lang]}</li>
                ))}
              </ul>
            </>
          )}
        </div>
      ) : (
        <>
          <button type="button" className="btn btn-ghost doc-btn" disabled={busy} onClick={askExpert}>
            {busy ? <Loader2 size={14} className="spin" /> : <UserCheck size={16} />} {t.askExpert}
          </button>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
        </>
      )}

      {reply && (
        <div className="doc-reply">
          <strong>{t.expertReply}</strong>
          <p>{reply.message}</p>
          {reply.decision === 'needs_visit' && <p>{t.needsVisit}</p>}
          {reply.decision === 'not_plant_issue' && <p>{t.notPlant}</p>}
        </div>
      )}

      {d && !d.healthy && <OutcomeForm c={c} lang={lang} config={config} onUpdated={onUpdated} />}
    </div>
  );
}