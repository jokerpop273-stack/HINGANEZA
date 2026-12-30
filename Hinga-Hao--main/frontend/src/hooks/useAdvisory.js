import { useCallback, useEffect, useState } from 'react';
import {
  fetchErosionAnalysis,
  fetchIrrigationAdvice,
  getErrorMessage,
  isCancel,
} from '../services/api';

const EMPTY = { data: null, loading: false, error: null };

// Loads one resource for a parcel; cancels in-flight requests when inputs change.
function useResource(fetcher, parcelId, reloadKey) {
  const [state, setState] = useState(EMPTY);

  useEffect(() => {
    if (!parcelId) {
      setState(EMPTY);
      return undefined;
    }
    const controller = new AbortController();
    setState({ data: null, loading: true, error: null });
    fetcher(parcelId, controller.signal)
      .then((data) => setState({ data, loading: false, error: null }))
      .catch((e) => {
        if (isCancel(e)) return;
        setState({ data: null, loading: false, error: getErrorMessage(e) });
      });
    return () => controller.abort();
  }, [fetcher, parcelId, reloadKey]);

  return state;
}

// Fetches only while the drawer is open and a parcel is selected.
export function useAdvisory(parcelId, enabled, texture) {
  const [reloadKey, setReloadKey] = useState(0);
  const id = enabled ? parcelId : null;

  const fetchIrrigation = useCallback(
    (pid, signal) => fetchIrrigationAdvice(pid, texture, signal),
    [texture]
  );

  const erosion = useResource(fetchErosionAnalysis, id, reloadKey);
  const irrigation = useResource(fetchIrrigation, id, reloadKey);
  const reload = useCallback(() => setReloadKey((k) => k + 1), []);

  return { erosion, irrigation, reload };
}