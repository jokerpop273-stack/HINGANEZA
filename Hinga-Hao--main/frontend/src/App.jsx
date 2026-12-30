import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bell,
  Droplets,
  Loader2,
  LogOut,
  MessageCircle,
  RefreshCw,
  Sprout,
  Stethoscope,
} from 'lucide-react';

import AdvisoryDrawer from './components/advisory/AdvisoryDrawer';
import AlertsDrawer from './components/alerts/AlertsDrawer';
import LoginScreen from './components/auth/LoginScreen';
import ChatDrawer from './components/chat/ChatDrawer';
import PlantDoctorDrawer from './components/doctor/PlantDoctorDrawer';
import MapView from './components/map/MapView';
import { useAlerts } from './hooks/useAlerts';
import { useAuth } from './hooks/useAuth';
import { useParcels } from './hooks/useParcels';
import { fetchHealth, isCancel } from './services/api';

const STATUS_LABEL = { checking: 'Checking API…', online: 'API online', offline: 'API offline' };

function Dashboard({ user, onLogout }) {
  const { parcels, loading, error, reload, addParcel } = useParcels();
  const { alerts, error: alertsError, unreadCount, refresh, markRead } = useAlerts();
  const [selectedParcelId, setSelectedParcelId] = useState(null);
  const [chatOpen, setChatOpen] = useState(false);
  // Only one of the three left-hand panels is open at a time.
  const [leftPanel, setLeftPanel] = useState(null); // null | 'alerts' | 'advisory' | 'doctor'
  const [apiStatus, setApiStatus] = useState('checking');

  useEffect(() => {
    const controller = new AbortController();
    const check = () =>
      fetchHealth(controller.signal)
        .then(() => setApiStatus('online'))
        .catch((e) => {
          if (!isCancel(e)) setApiStatus('offline');
        });
    check();
    const timer = setInterval(check, 30000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, []);

  const selectedParcel = parcels.find((p) => p.id === selectedParcelId) ?? null;
  const toggle = (name) => setLeftPanel((current) => (current === name ? null : name));
  const close = () => setLeftPanel(null);

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand">
          <Sprout size={26} />
          <h1>
            Rwanda Smart Agri Decision Support System
            <small>Satellite insights and agronomic advice for Rwandan farmers</small>
          </h1>
        </div>
        <div className="header-actions">
          <span className={`status-pill status-${apiStatus}`}>{STATUS_LABEL[apiStatus]}</span>
          <span className="status-pill">{user.phone_masked}</span>

          <button
            type="button"
            className={`btn btn-ghost icon-badge ${leftPanel === 'doctor' ? 'btn-active' : ''}`}
            onClick={() => toggle('doctor')}
            aria-expanded={leftPanel === 'doctor'}
            aria-controls="doctor-panel"
          >
            <Stethoscope size={16} /> Muganga w'ibimera
          </button>

          <button
            type="button"
            className={`btn btn-ghost icon-badge ${leftPanel === 'advisory' ? 'btn-active' : ''}`}
            onClick={() => toggle('advisory')}
            aria-expanded={leftPanel === 'advisory'}
            aria-controls="advisory-panel"
          >
            <Droplets size={16} /> Land advice
          </button>

          <button
            type="button"
            className={`btn btn-ghost icon-badge ${leftPanel === 'alerts' ? 'btn-active' : ''}`}
            onClick={() => toggle('alerts')}
            aria-expanded={leftPanel === 'alerts'}
            aria-controls="alerts-panel"
          >
            <Bell size={16} /> Alerts
            {unreadCount > 0 && <span className="badge">{unreadCount}</span>}
          </button>

          <button type="button" className="btn btn-accent" onClick={() => setChatOpen((o) => !o)}>
            <MessageCircle size={16} /> EjoChat
          </button>
          <button type="button" className="btn btn-ghost" onClick={onLogout} aria-label="Log out">
            <LogOut size={16} />
          </button>
        </div>
      </header>

      {loading && (
        <div className="strip">
          <Loader2 size={14} className="spin" /> Loading parcels…
        </div>
      )}
      {error && (
        <div className="strip strip-error" role="alert">
          <AlertTriangle size={14} /> {error}
          <button type="button" className="btn btn-ghost" onClick={reload}>
            <RefreshCw size={14} /> Retry
          </button>
        </div>
      )}

      <main className="map-region">
        <MapView
          parcels={parcels}
          parcelsLoading={loading}
          parcelsError={error}
          selectedParcelId={selectedParcelId}
          onSelectParcel={setSelectedParcelId}
          onCreateParcel={addParcel}
        />
        <AlertsDrawer
          open={leftPanel === 'alerts'}
          onClose={close}
          alerts={alerts}
          error={alertsError}
          parcels={parcels}
          selectedParcel={selectedParcel}
          onMarkRead={markRead}
          onRefresh={refresh}
        />
        <AdvisoryDrawer open={leftPanel === 'advisory'} onClose={close} parcel={selectedParcel} />
        <PlantDoctorDrawer open={leftPanel === 'doctor'} onClose={close} parcel={selectedParcel} />
        <ChatDrawer open={chatOpen} onClose={() => setChatOpen(false)} parcel={selectedParcel} />
      </main>
    </div>
  );
}

export default function App() {
  const { user, checking, login, logout } = useAuth();

  if (checking) {
    return (
      <div className="login-wrap">
        <Loader2 size={28} className="spin" />
      </div>
    );
  }
  if (!user) return <LoginScreen onLogin={login} />;
  return <Dashboard user={user} onLogout={logout} />;
}