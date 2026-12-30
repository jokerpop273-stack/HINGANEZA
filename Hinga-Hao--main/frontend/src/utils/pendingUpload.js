// Keeps ONE unsent photo in the browser so a dropped connection never loses it.
const KEY = 'agri_doctor_pending';

function blobToDataUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

export async function savePending({ blob, crop, parcelId }) {
  try {
    const dataUrl = await blobToDataUrl(blob);
    localStorage.setItem(KEY, JSON.stringify({ crop, parcelId, dataUrl, savedAt: Date.now() }));
    return true;
  } catch {
    return false; // storage full or unavailable
  }
}

export function hasPending() {
  try {
    return localStorage.getItem(KEY) !== null;
  } catch {
    return false;
  }
}

export async function loadPending() {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const { crop, parcelId, dataUrl } = JSON.parse(raw);
    const blob = await (await fetch(dataUrl)).blob();
    return { blob, crop, parcelId };
  } catch {
    clearPending();
    return null;
  }
}

export function clearPending() {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // nothing to clear
  }
}