import { useState } from 'react';
import { Loader2, MapPin, X } from 'lucide-react';

const CROPS = ['maize', 'beans', 'cassava', 'potato', 'banana', 'coffee', 'tea', 'rice', 'sorghum', 'other'];
const UPI_PATTERN = /^\d\/\d{2}\/\d{2}\/\d{2}\/\d{1,6}$/;
const INITIAL = { upi: '', name: '', crop: 'maize', n: '', p: '', k: '', smsOptIn: true };
const toNum = (v) => (v === '' ? null : Number(v));
const normalize = (v) => v.replace(/\s/g, '').replace(/[\\-]/g, '/');

export default function UpiPanel({ saving, error, onSubmit, firstTime = false, onClose }) {
  const [form, setForm] = useState(INITIAL);
  const [localError, setLocalError] = useState(null);
  const update = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const [position, setPosition] = useState(null);
  const [locating, setLocating] = useState(false);

  const locate = () => {
    if (!navigator.geolocation) {
      setLocalError('This device cannot share its location');
      return;
    }
    setLocating(true);
    setLocalError(null);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setPosition({ lat: coords.latitude, lng: coords.longitude, accuracy: coords.accuracy });
        setLocating(false);
      },
      () => {
        setLocalError('Ntibishobotse kubona aho uri. (Could not get your location.)');
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 15000 }
    );
  };
  const toggleSms = (e) => setForm((f) => ({ ...f, smsOptIn: e.target.checked }));

  const submit = async (e) => {
    e.preventDefault();
    if (saving) return;
    const upi = normalize(form.upi);
    if (!UPI_PATTERN.test(upi)) {
      setLocalError('UPI must look like 1/03/05/01/1234');
      return;
    }
    setLocalError(null);
    const soil = [form.n, form.p, form.k].every((v) => v === '')
      ? null
      : { n: toNum(form.n), p: toNum(form.p), k: toNum(form.k) };
    const ok = await onSubmit({
      upi,
      name: form.name.trim() || null,
      crop: form.crop,
      soil,
      sms_opt_in: form.smsOptIn,
      ...(position && { lat: position.lat, lng: position.lng }),
    });
    if (ok) {
      setForm(INITIAL);
      setPosition(null);
    }
  };

  const shownError = localError || error;

  return (
    <form className="panel draw-panel" onSubmit={submit}>
      <div className="panel-head">
        <h2 className="panel-title">
          <MapPin size={16} /> {firstTime ? 'Welcome / Murakaza neza' : 'Add land by UPI'}
        </h2>
        {onClose && (
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close" disabled={saving}>
            <X size={16} />
          </button>
        )}
      </div>

      {firstTime && (
        <p className="muted">
          Tangira wandika ubutaka bwawe ukoresheje UPI. (Start by registering your land with its UPI.)
        </p>
      )}

      <label className="field">
        UPI
        <input
          type="text"
          value={form.upi}
          onChange={update('upi')}
          placeholder="1/03/05/01/1234"
          maxLength={40}
          required
        />
      </label>

      <button type="button" className="btn btn-ghost" onClick={locate} disabled={locating || saving}>
        {locating ? <Loader2 size={14} className="spin" /> : <MapPin size={14} />} Ndi mu murima wanjye (I am in my field)
      </button>
      {position && (
        <p className="muted">
          Location saved, accurate to about {Math.round(position.accuracy)} m.
        </p>
      )}

      <label className="field">
        Name (optional)
        <input type="text" maxLength={80} value={form.name} onChange={update('name')} />
      </label>

      <label className="field">
        Crop
        <select value={form.crop} onChange={update('crop')}>
          {CROPS.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </label>

      <div className="npk-row">
        {['n', 'p', 'k'].map((key) => (
          <label key={key} className="field">
            {key.toUpperCase()} (mg/kg)
            <input
              type="number"
              min="0"
              step="any"
              value={form[key]}
              onChange={update(key)}
              placeholder="optional"
            />
          </label>
        ))}
      </div>

      <label className="check-row">
        <input type="checkbox" checked={form.smsOptIn} onChange={toggleSms} />
        <span>Nshaka impuruza z'ikirere kuri SMS (weather alerts by SMS to my login number)</span>
      </label>

      {shownError && (
        <p className="form-error" role="alert">
          {shownError}
        </p>
      )}

      <div className="btn-row">
        <button type="submit" className="btn btn-primary" disabled={saving || !form.upi.trim()}>
          {saving ? <Loader2 size={14} className="spin" /> : <MapPin size={14} />} Find and save
        </button>
      </div>
    </form>
  );
}