import { useEffect, useState } from 'react';
import { Loader2, RefreshCw } from 'lucide-react';
import { fetchDiagnoses, isCancel } from '../../services/api';
import CaseCard from './CaseCard';
import { errorText } from './errors';
import { CROP_LABELS, STR } from './strings';

export default function History({ lang, config, reloadKey }) {
  const t = STR[lang];
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchDiagnoses(controller.signal)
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
  }, [reloadKey, tick, t]);

  const update = (c) => setItems((prev) => prev.map((x) => (x.id === c.id ? c : x)));

  if (loading) {
    return (
      <p className="doc-muted">
        <Loader2 size={14} className="spin" /> {t.loading}
      </p>
    );
  }
  if (error) {
    return (
      <div className="doc-stack">
        <p className="form-error" role="alert">
          {error}
        </p>
        <button type="button" className="btn btn-ghost" onClick={() => setTick((n) => n + 1)}>
          <RefreshCw size={14} /> {t.retry}
        </button>
      </div>
    );
  }
  if (items.length === 0) return <p className="doc-muted">{t.historyEmpty}</p>;

  return (
    <div className="doc-list">
      {items.map((c) => (
        <div key={c.id}>
          <button type="button" className="doc-row" onClick={() => setOpenId(openId === c.id ? null : c.id)}>
            <span>
              <strong>{CROP_LABELS[c.crop]?.[lang] ?? c.crop}</strong>
              <br />
              <small>
                {new Date(c.created_at).toLocaleDateString(lang === 'rw' ? 'rw-RW' : 'en-GB')} ·{' '}
                {c.diagnosis ? c.diagnosis.name[lang] : t.noDiagnosis}
              </small>
            </span>
            <span className={`doc-pill ${c.status}`}>{t.status[c.status]}</span>
          </button>
          {openId === c.id && (
            <div style={{ padding: '10px 4px' }}>
              <CaseCard c={c} lang={lang} config={config} onUpdated={update} />
            </div>
          )}
        </div>
      ))}
    </div>
  );
}