import { useEffect, useState } from 'react';
import { fetchSatelliteLayer, getErrorMessage, isCancel } from '../services/api';

// bounds = [south, west, north, east]
export function useSatelliteLayer(layer, bounds) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const boundsKey = bounds ? bounds.map((v) => v.toFixed(3)).join(',') : null;

  useEffect(() => {
    if (layer === 'none' || !bounds) {
      setData(null);
      setError(null);
      setLoading(false);
      return undefined;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    fetchSatelliteLayer(
      {
        layer,
        min_lat: bounds[0],
        min_lng: bounds[1],
        max_lat: bounds[2],
        max_lng: bounds[3],
        grid: 12,
      },
      controller.signal
    )
      .then((result) => {
        setData(result);
        setLoading(false);
      })
      .catch((e) => {
        if (isCancel(e)) return;
        setData(null);
        setError(getErrorMessage(e));
        setLoading(false);
      });

    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layer, boundsKey]);

  return { data, loading, error };
}