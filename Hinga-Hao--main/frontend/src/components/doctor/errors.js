import { getErrorCode } from '../../services/api';

// Turns an API error into a short farmer-friendly message in the chosen language.
export function errorText(error, t) {
  if (!error?.response) return t.errors.network;
  const code = getErrorCode(error);
  return (code && t.errors[code]) || t.errors.default;
}