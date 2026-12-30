import { useCallback, useEffect, useState } from 'react';
import { fetchAlerts, getErrorMessage, isCancel, markAlertRead } from '../services/api';

const POLL_MS = 60000;

export function useAlerts() {
  const [alerts, setAlerts] = useState([]);
  const [error, setError] = useState(null);

  const load = useCallback(async (signal) => {
    try {
      setAlerts(await fetchAlerts({}, signal));
      setError(null);
    } catch (e) {
      if (isCancel(e)) return;
      setError(getErrorMessage(e));
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    const timer = setInterval(() => load(controller.signal), POLL_MS);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [load]);

  const refresh = useCallback(() => load(), [load]);

  const markRead = useCallback(
    async (id) => {
      setAlerts((prev) => prev.map((a) => (a.id === id ? { ...a, read: true } : a)));
      try {
        await markAlertRead(id);
      } catch (e) {
        setError(getErrorMessage(e));
        load();
      }
    },
    [load]
  );

  const unreadCount = alerts.filter((a) => !a.read).length;
  return { alerts, error, unreadCount, refresh, markRead };
}