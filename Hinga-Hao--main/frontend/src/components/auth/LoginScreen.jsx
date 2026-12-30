import { useState } from 'react';
import { Loader2, LogIn, Sprout } from 'lucide-react';
import { getErrorMessage, requestOtp } from '../../services/api';

export default function LoginScreen({ onLogin }) {
  const [step, setStep] = useState('phone');
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const sendCode = async (e) => {
    e?.preventDefault();
    if (busy || !phone.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await requestOtp(phone.trim());
      setStep('code');
      setCode('');
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const confirm = async (e) => {
    e.preventDefault();
    if (busy || code.length !== 6) return;
    setBusy(true);
    setError(null);
    try {
      await onLogin(phone.trim(), code);
    } catch (err) {
      setError(getErrorMessage(err));
      setBusy(false);
    }
  };

  return (
    <div className="login-wrap">
      <div className="login-card">
        <div className="login-brand">
          <Sprout size={28} />
          <h1>Rwanda Smart Agri</h1>
        </div>
        <p className="muted">Injira / Log in with your phone number</p>

        {step === 'phone' ? (
          <form onSubmit={sendCode}>
            <label className="field">
              Nimero ya telefone (Phone number)
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="0788 123 456"
                maxLength={20}
                autoFocus
                required
              />
            </label>
            {error && (
              <p className="form-error" role="alert">
                {error}
              </p>
            )}
            <button type="submit" className="btn btn-primary login-btn" disabled={busy || !phone.trim()}>
              {busy ? <Loader2 size={14} className="spin" /> : <LogIn size={14} />} Ohereza kode (Send code)
            </button>
          </form>
        ) : (
          <form onSubmit={confirm}>
            <p className="muted">Code sent by SMS to {phone}.</p>
            <label className="field">
              Kode y'imibare 6 (6-digit code)
              <input
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                placeholder="123456"
                autoFocus
                required
              />
            </label>
            {error && (
              <p className="form-error" role="alert">
                {error}
              </p>
            )}
            <button type="submit" className="btn btn-primary login-btn" disabled={busy || code.length !== 6}>
              {busy ? <Loader2 size={14} className="spin" /> : <LogIn size={14} />} Injira (Log in)
            </button>
            <div className="btn-row login-links">
              <button type="button" className="btn btn-ghost" onClick={sendCode} disabled={busy}>
                Resend code
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  setStep('phone');
                  setError(null);
                }}
                disabled={busy}
              >
                Change number
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}