import axios from 'axios';

const ROOT = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000';
const TOKEN_KEY = 'agri_token';

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // storage unavailable: the user will simply have to log in again
  }
}

const client = axios.create({
  baseURL: `${ROOT}/api/v1`,
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' },
});

client.interceptors.request.use((config) => {
  const token = getToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

client.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401 && getToken()) {
      setToken(null);
      window.dispatchEvent(new Event('auth:expired'));
    }
    return Promise.reject(error);
  }
);

export const isCancel = axios.isCancel;

// Some endpoints return detail as { code, message }; this returns the machine code.
export function getErrorCode(error) {
  const detail = error?.response?.data?.detail;
  return detail && typeof detail === 'object' && !Array.isArray(detail) ? detail.code ?? null : null;
}

export function getErrorMessage(error) {
  if (error?.response) {
    const detail = error.response.data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return detail.map((d) => d.msg).join('; ');
    if (detail && typeof detail === 'object' && detail.message) return detail.message;
    return `Server error (${error.response.status})`;
  }
  if (error?.code === 'ECONNABORTED') return 'The request timed out. Please try again.';
  if (error?.request) return 'Cannot reach the server. Is the backend running on port 8000?';
  return error?.message ?? 'Unexpected error';
}

export async function fetchHealth(signal) {
  const { data } = await axios.get(`${ROOT}/health`, { signal, timeout: 5000 });
  return data;
}

// ---- auth ----
export async function requestOtp(phone) {
  const { data } = await client.post('/auth/request-otp', { phone });
  return data;
}

export async function verifyOtp(phone, code) {
  const { data } = await client.post('/auth/verify', { phone, code });
  return data;
}

export async function fetchMe(signal) {
  const { data } = await client.get('/auth/me', { signal });
  return data;
}

export async function logoutRequest() {
  await client.post('/auth/logout');
}

// ---- parcels, satellite, chat ----
export async function fetchParcels(signal) {
  const { data } = await client.get('/parcels', { signal });
  return data;
}

export async function createParcel(payload) {
  const { data } = await client.post('/parcels', payload);
  return data;
}

export async function fetchSatelliteLayer(params, signal) {
  const { data } = await client.get('/satellite/ndvi', { params, signal });
  return data;
}

export async function sendChatMessage(payload) {
  const { data } = await client.post('/chat/recommend', payload, { timeout: 30000 });
  return data;
}

// ---- alerts ----
export async function fetchAlerts(params, signal) {
  const { data } = await client.get('/alerts', { params, signal });
  return data;
}

export async function markAlertRead(id) {
  const { data } = await client.post(`/alerts/${id}/read`);
  return data;
}

export async function simulateAlerts(parcelId, scenario = 'storm') {
  const { data } = await client.post(`/alerts/simulate/${parcelId}`, null, {
    params: { scenario },
  });
  return data;
}

// ---- advisory (erosion + irrigation) ----
export async function fetchErosionAnalysis(parcelId, signal) {
  const { data } = await client.get('/erosion-analysis', { params: { parcel_id: parcelId }, signal });
  return data;
}

export async function fetchIrrigationAdvice(parcelId, texture, signal) {
  const params = { parcel_id: parcelId };
  if (texture) params.soil_texture = texture;
  const { data } = await client.get('/irrigation-advice', { params, signal });
  return data;
}

// ---- plant doctor ----
export async function fetchDoctorConfig(signal) {
  const { data } = await client.get('/doctor/config', { signal });
  return data;
}

export async function diagnosePlant({ blob, crop, parcelId, onProgress, signal }) {
  const form = new FormData();
  form.append('image', blob, 'leaf.jpg');
  form.append('crop', crop);
  if (parcelId) form.append('parcel_id', parcelId);
  const { data } = await client.post('/diagnose', form, {
    timeout: 90000, // slow rural connections + model cold start
    signal,
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (e) => onProgress?.(e.total ? Math.round((e.loaded * 100) / e.total) : null),
  });
  return data;
}

export async function fetchDiagnoses(signal) {
  const { data } = await client.get('/diagnoses', { signal });
  return data;
}

export async function sendOutcome(id, outcome, actions) {
  const { data } = await client.post(`/diagnoses/${id}/outcome`, { outcome, actions });
  return data;
}

export async function escalateCase(id) {
  const { data } = await client.post(`/diagnoses/${id}/escalate`);
  return data;
}

export async function fetchQueue(params, signal) {
  const { data } = await client.get('/agronomist/queue', { params, signal });
  return data;
}

export async function respondToCase(id, payload) {
  const { data } = await client.post(`/agronomist/cases/${id}/respond`, payload);
  return data;
}

// The image needs the login token, so it is fetched as a blob instead of used in <img src>.
export async function fetchCaseImageUrl(id, signal) {
  const res = await client.get(`/diagnoses/${id}/image`, { responseType: 'blob', signal });
  return URL.createObjectURL(res.data);
}