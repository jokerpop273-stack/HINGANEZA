import { useCallback, useEffect, useState } from 'react';
import { fetchMe, getToken, isCancel, logoutRequest, setToken, verifyOtp } from '../services/api';

export function useAuth() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(Boolean(getToken()));

  useEffect(() => {
    if (!getToken()) return undefined;
    const controller = new AbortController();
    fetchMe(controller.signal)
      .then((u) => {
        setUser(u);
        setChecking(false);
      })
      .catch((e) => {
        if (isCancel(e)) return;
        setChecking(false);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const onExpired = () => setUser(null);
    window.addEventListener('auth:expired', onExpired);
    return () => window.removeEventListener('auth:expired', onExpired);
  }, []);

  const login = useCallback(async (phone, code) => {
    const data = await verifyOtp(phone, code);
    setToken(data.token);
    setUser(data.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutRequest();
    } catch {
      // ignore: the local session is cleared either way
    }
    setToken(null);
    setUser(null);
  }, []);

  return { user, checking, login, logout };
}