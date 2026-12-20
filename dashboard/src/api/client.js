/**
 * The one place the app talks to the API.
 *
 * - Same-origin requests to /api/v1 (Vite proxies them in development), so
 *   the httpOnly session cookie is sent automatically and never touched by JS.
 * - Every failure becomes an ApiError with the server's stable `code`,
 *   a human message and per-field messages for forms.
 */

const BASE = "/api/v1";

export class ApiError extends Error {
  constructor(status, code, message, fields = {}, requestId = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.requestId = requestId;
  }
}

let unauthorizedHandler = null;

/** Called when any request (other than the session check itself) gets 401. */
export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export async function api(path, { method = "GET", body, signal, keepalive = false } = {}) {
  const init = { method, credentials: "same-origin", signal, keepalive, headers: {} };
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(BASE + path, init);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError(0, "network_error", "Can't reach the ErgoAI server. Check your connection and that the API is running.");
  }

  if (response.status === 204) return null;

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const error = data?.error ?? {};
    if (response.status === 401 && path !== "/auth/me" && !path.startsWith("/auth/login")) {
      unauthorizedHandler?.();
    }
    throw new ApiError(
      response.status,
      error.code ?? "http_error",
      error.message ?? `The server answered with status ${response.status}.`,
      error.fields ?? {},
      error.request_id ?? null,
    );
  }
  return data;
}

const query = (params) => {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
};

// --- Endpoints, grouped by feature -----------------------------------------

export const authApi = {
  me: () => api("/auth/me"),
  register: (body) => api("/auth/register", { method: "POST", body }),
  login: (body) => api("/auth/login", { method: "POST", body }),
  logout: () => api("/auth/logout", { method: "POST" }),
  updateProfile: (body) => api("/auth/me", { method: "PATCH", body }),
  changePassword: (body) => api("/auth/password", { method: "POST", body }),
  revokeOtherSessions: () => api("/auth/sessions/revoke-others", { method: "POST" }),
  deleteAccount: (password) => api("/auth/me", { method: "DELETE", body: { password } }),
};

export const setupsApi = {
  list: (includeArchived = false) => api(`/setups${query({ include_archived: includeArchived || undefined })}`),
  get: (id) => api(`/setups/${id}`),
  create: (body) => api("/setups", { method: "POST", body }),
  update: (id, body) => api(`/setups/${id}`, { method: "PATCH", body }),
  archive: (id) => api(`/setups/${id}/archive`, { method: "POST" }),
  unarchive: (id) => api(`/setups/${id}/unarchive`, { method: "POST" }),
  calibrations: (id) => api(`/setups/${id}/calibrations`),
  calibrate: (id, body) => api(`/setups/${id}/calibrations`, { method: "POST", body }),
  restoreCalibration: (id, calibrationId) =>
    api(`/setups/${id}/calibrations/${calibrationId}/restore`, { method: "POST" }),
};

export const monitoringApi = {
  start: (setupId) => api("/monitoring/sessions", { method: "POST", body: { setup_id: setupId } }),
  heartbeat: (sessionId, activeSeconds) =>
    api(`/monitoring/sessions/${sessionId}/heartbeat`, { method: "POST", body: { active_seconds: activeSeconds } }),
  end: (sessionId, activeSeconds, { keepalive = false } = {}) =>
    api(`/monitoring/sessions/${sessionId}/end`, { method: "POST", body: { active_seconds: activeSeconds }, keepalive }),
  event: (sessionId, deviations) =>
    api(`/monitoring/sessions/${sessionId}/events`, { method: "POST", body: deviations }),
  sessions: (params = {}) => api(`/monitoring/sessions${query(params)}`),
  events: (params = {}) => api(`/events${query(params)}`),
};

export const analyticsApi = {
  summary: (days, setupId) => api(`/analytics/summary${query({ days, setup_id: setupId })}`),
  timeseries: (days, bucket, setupId) => api(`/analytics/timeseries${query({ days, bucket, setup_id: setupId })}`),
  hourly: (days, setupId) => api(`/analytics/hourly${query({ days, setup_id: setupId })}`),
  compare: (setupIds, days) => api(`/analytics/compare${query({ setup_ids: setupIds.join(","), days })}`),
};

export const aiApi = {
  tip: (setupId) => api(`/recommendations${query({ setup_id: setupId })}`),
  refreshTip: (setupId) => api("/recommendations/refresh", { method: "POST", body: { setup_id: setupId ?? null } }),
  conversations: () => api("/assistant/conversations"),
  createConversation: () => api("/assistant/conversations", { method: "POST" }),
  conversation: (id) => api(`/assistant/conversations/${id}`),
  send: (id, content) => api(`/assistant/conversations/${id}/messages`, { method: "POST", body: { content } }),
  deleteConversation: (id) => api(`/assistant/conversations/${id}`, { method: "DELETE" }),
};
