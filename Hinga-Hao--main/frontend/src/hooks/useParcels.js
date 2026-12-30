import { useCallback, useEffect, useState } from 'react';
import { createParcel, fetchParcels, getErrorMessage, isCancel } from '../services/api';

export function useParcels() {
  const [parcels, setParcels] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = useCallback(async (signal) => {
    setLoading(true);
    setError(null);
    try {
      setParcels(await fetchParcels(signal));
      setLoading(false);
    } catch (e) {
      if (isCancel(e)) return;
      setError(getErrorMessage(e));
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const reload = useCallback(() => load(), [load]);

  const addParcel = useCallback(async (payload) => {
    const created = await createParcel(payload);
    setParcels((prev) => [created, ...prev]);
    return created;
  }, []);

  return { parcels, loading, error, reload, addParcel };
}