import { useCallback, useEffect, useRef, useState } from 'react';
import { Camera, ImagePlus, Loader2, RefreshCw, Send, WifiOff } from 'lucide-react';
import { diagnosePlant } from '../../services/api';
import { compressImage } from '../../utils/imageCompress';
import { clearPending, hasPending, loadPending, savePending } from '../../utils/pendingUpload';
import CaseCard from './CaseCard';
import { errorText } from './errors';
import { CROPS, CROP_LABELS, STR } from './strings';

export default function NewCheck({ lang, parcel, config, onDone }) {
  const t = STR[lang];
  const [crop, setCrop] = useState(parcel?.crop && CROPS.includes(parcel.crop) ? parcel.crop : 'maize');
  const [photo, setPhoto] = useState(null);
  const [phase, setPhase] = useState('idle'); // idle | compressing | uploading
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [queued, setQueued] = useState(hasPending());
  const phaseRef = useRef(phase);
  const previewRef = useRef(null);
  phaseRef.current = phase;

  useEffect(() => {
    if (parcel?.crop && CROPS.includes(parcel.crop)) setCrop(parcel.crop);
  }, [parcel?.id, parcel?.crop]);

  useEffect(
    () => () => {
      if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    },
    []
  );

  const onPick = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setError(null);
    setPhase('compressing');
    try {
      const out = await compressImage(file);
      if (previewRef.current) URL.revokeObjectURL(previewRef.current);
      const preview = URL.createObjectURL(out.blob);
      previewRef.current = preview;
      setPhoto({
        blob: out.blob,
        preview,
        kb: Math.round(out.bytes / 1024),
        originalKb: Math.round(out.originalBytes / 1024),
      });
    } catch {
      setError(t.errors.imageRead);
    } finally {
      setPhase('idle');
    }
  };

  const submit = useCallback(
    async (override) => {
      const item = override ?? { blob: photo?.blob, crop, parcelId: parcel?.id ?? null };
      if (!item.blob) return;

      if (!navigator.onLine) {
        const saved = await savePending(item);
        setQueued(saved);
        setError(saved ? t.offlineSaved : t.errors.network);
        return;
      }

      setPhase('uploading');
      setProgress(0);
      setError(null);
      try {
        const res = await diagnosePlant({
          blob: item.blob,
          crop: item.crop,
          parcelId: item.parcelId,
          onProgress: (p) => setProgress(p ?? 0),
        });
        clearPending();
        setQueued(false);
        setResult(res);
        onDone?.(res);
      } catch (e) {
        if (!e?.response) {
          // Connection dropped: keep the photo so it can be sent later.
          const saved = await savePending(item);
          setQueued(saved);
          setError(saved ? t.offlineSaved : t.errors.network);
        } else {
          setError(errorText(e, t));
        }
      } finally {
        setPhase('idle');
      }
    },
    [photo, crop, parcel?.id, t, onDone]
  );

  // Send the saved photo automatically when the connection comes back.
  useEffect(() => {
    const onOnline = async () => {
      if (!hasPending() || phaseRef.current === 'uploading') return;
      const item = await loadPending();
      if (item) submit(item);
    };
    window.addEventListener('online', onOnline);
    return () => window.removeEventListener('online', onOnline);
  }, [submit]);

  const sendQueued = async () => {
    const item = await loadPending();
    if (item) submit(item);
    else setQueued(false);
  };

  const reset = () => {
    setResult(null);
    setPhoto(null);
    setError(null);
  };

  if (result) {
    return (
      <div className="doc-stack">
        <CaseCard c={result} lang={lang} config={config} onUpdated={setResult} />
        <button type="button" className="btn btn-primary doc-btn" onClick={reset}>
          <RefreshCw size={16} /> {t.another}
        </button>
      </div>
    );
  }

  const busy = phase !== 'idle';

  return (
    <div className="doc-stack">
      {queued && (
        <div className="doc-banner">
          <WifiOff size={16} /> {t.queuedBanner}
          <button type="button" className="btn btn-ghost" onClick={sendQueued} disabled={busy}>
            {t.sendQueued}
          </button>
        </div>
      )}

      <label className="doc-field">
        {t.cropLabel}
        <select value={crop} onChange={(e) => setCrop(e.target.value)}>
          {CROPS.map((c) => (
            <option key={c} value={c}>
              {CROP_LABELS[c][lang]}
            </option>
          ))}
        </select>
      </label>

      <p className="doc-muted">{parcel ? t.parcelLine(parcel.name) : t.noParcel}</p>
      <p className="doc-tip">{t.tips}</p>

      <div className="doc-btn-row">
        <label className="btn btn-primary doc-btn">
          <Camera size={18} /> {t.camera}
          <input type="file" accept="image/*" capture="environment" hidden onChange={onPick} disabled={busy} />
        </label>
        <label className="btn btn-ghost doc-btn">
          <ImagePlus size={18} /> {t.gallery}
          <input type="file" accept="image/*" hidden onChange={onPick} disabled={busy} />
        </label>
      </div>

      {phase === 'compressing' && (
        <p className="doc-muted">
          <Loader2 size={14} className="spin" /> {t.compressing}
        </p>
      )}

      {photo && (
        <>
          <img className="doc-preview" src={photo.preview} alt="" />
          <p className="doc-muted">{t.photoInfo(photo.kb, photo.originalKb)}</p>
        </>
      )}

      <p className="doc-muted">{t.consent}</p>

      {phase === 'uploading' && (
        <div role="status" aria-live="polite">
          <div className="doc-progress">
            <div style={{ width: `${progress}%` }} />
          </div>
          <p className="doc-muted">{progress >= 100 ? t.analysing : t.sending(progress)}</p>
        </div>
      )}

      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}

      <button type="button" className="btn btn-primary doc-btn" disabled={!photo || busy} onClick={() => submit()}>
        {phase === 'uploading' ? <Loader2 size={16} className="spin" /> : <Send size={16} />} {t.send}
      </button>
    </div>
  );
}