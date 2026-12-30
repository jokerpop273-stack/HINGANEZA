import { useEffect, useState } from 'react';
import { Loader2, RefreshCw, Stethoscope, X } from 'lucide-react';
import { fetchDoctorConfig, isCancel } from '../../services/api';
import AgronomistQueue from './AgronomistQueue';
import History from './History';
import NewCheck from './NewCheck';
import { errorText } from './errors';
import { STR } from './strings';
import './doctor.css';

export default function PlantDoctorDrawer({ open, onClose, parcel }) {
  const [lang, setLang] = useState('rw');
  const [tab, setTab] = useState('new');
  const [config, setConfig] = useState(null);
  const [configError, setConfigError] = useState(null);
  const [historyKey, setHistoryKey] = useState(0);
  const [tick, setTick] = useState(0);
  const [everOpened, setEverOpened] = useState(false);
  const t = STR[lang];

  useEffect(() => {
    if (open) setEverOpened(true);
  }, [open]);

  useEffect(() => {
    if (!open || config) return undefined;
    const controller = new AbortController();
    setConfigError(null);
    fetchDoctorConfig(controller.signal)
      .then(setConfig)
      .catch((e) => {
        if (!isCancel(e)) setConfigError(errorText(e, STR[lang]));
      });
    return () => controller.abort();
  }, [open, config, tick, lang]);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  // Stay mounted after the first open so a half-finished check is not lost.
  if (!everOpened) return null;

  const isAgronomist = config?.role === 'agronomist';

  return (
    <aside id="doctor-panel" className="doc-drawer" hidden={!open} aria-label={t.title}>
      <header className="chat-header">
        <div>
          <h2>
            <Stethoscope size={18} /> {t.title}
          </h2>
          <small>HingaHao</small>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
          <X size={18} />
        </button>
      </header>

      <div className="doc-tabs">
        <button type="button" className={`doc-tab ${tab === 'new' ? 'active' : ''}`} onClick={() => setTab('new')}>
          {t.tabNew}
        </button>
        <button
          type="button"
          className={`doc-tab ${tab === 'history' ? 'active' : ''}`}
          onClick={() => setTab('history')}
        >
          {t.tabHistory}
        </button>
        {isAgronomist && (
          <button
            type="button"
            className={`doc-tab ${tab === 'queue' ? 'active' : ''}`}
            onClick={() => setTab('queue')}
          >
            {t.tabQueue}
          </button>
        )}
        <span className="doc-spacer" />
        <button type="button" className="doc-tab" onClick={() => setLang(lang === 'rw' ? 'en' : 'rw')}>
          {lang === 'rw' ? 'EN' : 'RW'}
        </button>
      </div>

      <div className="doc-body">
        {!config && !configError && (
          <p className="doc-muted">
            <Loader2 size={14} className="spin" /> {t.loading}
          </p>
        )}
        {configError && (
          <div className="doc-stack">
            <p className="form-error" role="alert">
              {configError}
            </p>
            <button type="button" className="btn btn-ghost" onClick={() => setTick((n) => n + 1)}>
              <RefreshCw size={14} /> {t.retry}
            </button>
          </div>
        )}
        {config && (
          <>
            <div hidden={tab !== 'new'}>
              <NewCheck
                lang={lang}
                parcel={parcel}
                config={config}
                onDone={() => setHistoryKey((k) => k + 1)}
              />
            </div>
            {tab === 'history' && <History lang={lang} config={config} reloadKey={historyKey} />}
            {tab === 'queue' && isAgronomist && <AgronomistQueue lang={lang} />}
          </>
        )}
      </div>
    </aside>
  );
}