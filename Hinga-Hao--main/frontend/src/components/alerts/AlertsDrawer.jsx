import { useEffect, useState } from 'react';
import { Check, CloudLightning, X } from 'lucide-react';
import { getErrorMessage, simulateAlerts } from '../../services/api';

const SMS_LABEL = { sent: 'SMS sent', failed: 'SMS failed', skipped: 'No SMS' };

export default function AlertsDrawer({
  open,
  onClose,
  alerts,
  error,
  parcels,
  selectedParcel,
  onMarkRead,
  onRefresh,
}) {
  const [testing, setTesting] = useState(false);
  const [testError, setTestError] = useState(null);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const nameOf = (id) => parcels.find((p) => p.id === id)?.name ?? 'Parcel';

  const runTest = async (scenario) => {
    if (!selectedParcel) return;
    setTesting(true);
    setTestError(null);
    try {
      await simulateAlerts(selectedParcel.id, scenario);
      await onRefresh();
    } catch (e) {
      setTestError(getErrorMessage(e));
    } finally {
      setTesting(false);
    }
  };

  return (
    <aside id="alerts-panel" className="alerts-drawer open" aria-label="Weather alerts">
      <header className="chat-header">
        <div>
          <h2>
            <CloudLightning size={18} /> Weather alerts
          </h2>
          <small>Impuruza z'ikirere</small>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Close alerts">
          <X size={18} />
        </button>
      </header>

      {import.meta.env.DEV && (
        <div className="alert-test">
          <small>{selectedParcel ? `Test on: ${selectedParcel.name}` : 'Select a parcel to run a test'}</small>
          <div className="btn-row">
            <button
              type="button"
              className="btn btn-ghost"
              disabled={!selectedParcel || testing}
              onClick={() => runTest('storm')}
            >
              Test storm
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              disabled={!selectedParcel || testing}
              onClick={() => runTest('heat')}
            >
              Test heat
            </button>
          </div>
          {testError && (
            <p className="form-error" role="alert">
              {testError}
            </p>
          )}
        </div>
      )}

      <div className="alert-list">
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        {alerts.length === 0 && !error && (
          <p className="muted">No alerts. The forecast is checked every 3 hours.</p>
        )}

        {alerts.map((a) => (
          <article key={a.id} className={`alert-card lvl-${a.level} ${a.read ? '' : 'unread'}`}>
            <div className="alert-head">
              <strong>{a.title_rw}</strong>
              <span className="alert-tag">{nameOf(a.parcel_id)}</span>
            </div>
            <p>{a.message_rw}</p>
            <ul className="alert-advice">
              {a.advice_rw.map((text, i) => (
                <li key={i}>{text}</li>
              ))}
            </ul>
            <div className="alert-foot">
              <small>
                {SMS_LABEL[a.sms_status]}
                {a.simulated ? ' · test' : ''}
              </small>
              {!a.read && (
                <button type="button" className="btn btn-ghost" onClick={() => onMarkRead(a.id)}>
                  <Check size={14} /> Mark read
                </button>
              )}
            </div>
          </article>
        ))}
      </div>
    </aside>
  );
}