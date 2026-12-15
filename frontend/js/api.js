/**
 * Shared REST API communication utility.
 * Supports JWT Bearer authentication with automatic refresh token rotation
 * as well as legacy DRF Token authentication (for Teacher portal compatibility).
 */

import { clearAuthStateAsync, getAuthState, setAuthState } from "./auth-storage.js";
import { isCapacitorNative, saveAndOpenNativeFile } from "./capacitor-native.js";
import { resolveApiBaseUrl } from "./config.js";

export function getApiBaseUrl() {
  return resolveApiBaseUrl();
}

function isPublicEndpoint(endpoint) {
  const normalized = endpoint.startsWith("/") ? endpoint : `/${endpoint}`;
  return (
    normalized.startsWith("/health") ||
    normalized.startsWith("/auth/login-options") ||
    normalized.startsWith("/auth/student/login") ||
    normalized.startsWith("/auth/teacher/login") ||
    normalized.startsWith("/auth/token/refresh") ||
    normalized.startsWith("/auth/reset-password/confirm")
  );
}

function getAuthorizationHeaderValue() {
  const auth = getAuthState();
  if (!auth) return null;
  if (auth.access) return `Bearer ${auth.access}`;
  if (auth.token) return `Token ${auth.token}`;
  return null;
}

let refreshInFlightPromise = null;

/**
 * Refresh the JWT access token using the stored refresh token.
 * Deduplicates concurrent refresh calls so refresh rotation never races.
 */
export async function refreshAccessToken() {
  if (refreshInFlightPromise) {
    return refreshInFlightPromise;
  }

  refreshInFlightPromise = (async () => {
    const auth = getAuthState();
    if (!auth?.refresh) {
      const err = new Error("No refresh token available.");
      err.status = 401;
      err.isAuthExpired = true;
      throw err;
    }

    const url = `${getApiBaseUrl()}/auth/token/refresh/`;
    const controller = new AbortController();
    const timerId = setTimeout(() => controller.abort(), 30000);

    let response;
    try {
      response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh: auth.refresh }),
        signal: controller.signal,
      });
    } catch (err) {
      const netErr = new Error(
        err.name === "AbortError"
          ? "Request timed out. Please check your internet connection."
          : "Network error. Unable to reach the server."
      );
      netErr.isNetworkError = true;
      throw netErr;
    } finally {
      clearTimeout(timerId);
    }

    let payload = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }

    if (!response.ok || !payload?.data?.access) {
      if (response.status === 401 || response.status === 403) {
        await clearAuthStateAsync().catch(() => {});
      }
      const err = new Error(payload?.message || "Session expired. Please sign in again.");
      err.status = response.status;
      err.isAuthExpired = response.status === 401 || response.status === 403;
      err.payload = payload;
      throw err;
    }

    const updatedAuth = {
      ...auth,
      access: payload.data.access,
      refresh: payload.data.refresh || auth.refresh,
    };
    setAuthState(updatedAuth);
    return updatedAuth.access;
  })();

  try {
    return await refreshInFlightPromise;
  } finally {
    refreshInFlightPromise = null;
  }
}

function shouldAttemptTokenRefresh(endpoint, responseStatus, options) {
  if (responseStatus !== 401 || options._retried) return false;
  const normalized = endpoint.startsWith("/") ? endpoint : `/${endpoint}`;
  if (
    normalized.startsWith("/auth/token/refresh") ||
    normalized.startsWith("/auth/student/login") ||
    normalized.startsWith("/auth/teacher/login")
  ) {
    return false;
  }
  const auth = getAuthState();
  return Boolean(auth?.refresh);
}

export async function apiRequest(endpoint, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const normEp = endpoint.startsWith("/") ? endpoint : `/${endpoint}`;
  const isSafeGet = method === "GET" && !options._retried && !options.signal && !options.skipDedup;
  if (isSafeGet && _inFlightGets.has(normEp)) {
    return _inFlightGets.get(normEp);
  }

  const runPromise = _executeApiRequest(normEp, method, options);
  if (isSafeGet) {
    _inFlightGets.set(normEp, runPromise);
    runPromise.finally(() => {
      if (_inFlightGets.get(normEp) === runPromise) {
        _inFlightGets.delete(normEp);
      }
    });
  }
  return runPromise;
}

const _inFlightGets = new Map();

function _swrKey(endpoint) {
  const auth = getAuthState();
  const uid = auth?.user?.id || "anon";
  const role = auth?.role || "guest";
  const norm = endpoint.startsWith("/") ? endpoint : `/${endpoint}`;
  return `edurank_swr_${role}_${uid}_${norm}`;
}

export function getCachedApiResponse(endpoint, maxAgeMs = 120000) {
  if (isPublicEndpoint(endpoint)) return null;
  try {
    const raw = sessionStorage.getItem(_swrKey(endpoint));
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return null;
    if (Date.now() - Number(parsed.ts || 0) > maxAgeMs) return null;
    return parsed.data;
  } catch {
    return null;
  }
}

export function setCachedApiResponse(endpoint, data) {
  if (isPublicEndpoint(endpoint)) return;
  try {
    sessionStorage.setItem(_swrKey(endpoint), JSON.stringify({ ts: Date.now(), data }));
  } catch {
    // Ignore quota errors
  }
}

export async function apiRequestWithCache(endpoint, onData, options = {}) {
  const maxAgeMs = options.maxAgeMs ?? 180000;
  const cached = getCachedApiResponse(endpoint, maxAgeMs);
  if (cached && typeof onData === "function") {
    onData(cached, { fromCache: true });
  }
  const fresh = await apiRequest(endpoint, options);
  setCachedApiResponse(endpoint, fresh);
  if (typeof onData === "function") {
    onData(fresh, { fromCache: false });
  }
  return fresh;
}

async function _executeApiRequest(endpoint, method, options = {}) {
  const url = `${getApiBaseUrl()}${endpoint}`;
  const headers = new Headers(options.headers || {});

  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const authHeader = isPublicEndpoint(endpoint) ? null : getAuthorizationHeaderValue();
  if (authHeader && !headers.has("Authorization")) {
    headers.set("Authorization", authHeader);
  }

  const timeoutMs = options.timeoutMs ?? 45000;
  const controller = new AbortController();
  const timerId = setTimeout(() => controller.abort(), timeoutMs);

  let response;
  try {
    response = await fetch(url, {
      ...options,
      method,
      headers,
      signal: options.signal || controller.signal,
    });
  } catch (err) {
    const netErr = new Error(
      err.name === "AbortError"
        ? "Request timed out. Please check if the backend server is running."
        : "Unable to connect to the server. Please check your internet connection."
    );
    netErr.isNetworkError = true;
    throw netErr;
  } finally {
    clearTimeout(timerId);
  }

  if (shouldAttemptTokenRefresh(endpoint, response.status, options)) {
    const newAccessToken = await refreshAccessToken();
    const retryHeaders = new Headers(options.headers || {});
    if (!retryHeaders.has("Content-Type") && !(options.body instanceof FormData)) {
      retryHeaders.set("Content-Type", "application/json");
    }
    retryHeaders.set("Authorization", `Bearer ${newAccessToken}`);
    return apiRequest(endpoint, {
      ...options,
      headers: retryHeaders,
      _retried: true,
    });
  }

  let payload = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    payload = await response.json();
  } else {
    payload = await response.text();
  }

  if (!response.ok) {
    if (response.status === 401 && !isPublicEndpoint(endpoint)) {
      await clearAuthStateAsync().catch(() => {});
    }
    const message =
      (payload && typeof payload === "object" && payload.message) ||
      `Request failed with status ${response.status}`;
    const error = new Error(message);
    error.status = response.status;
    error.payload = payload;
    error.isAuthExpired = response.status === 401;
    throw error;
  }

  return payload;
}

export async function checkApiHealth() {
  return apiRequest("/health/", { method: "GET" });
}

export async function downloadApiFile(endpoint, options = {}, defaultFilename = "download.xlsx") {
  const url = `${getApiBaseUrl()}${endpoint.startsWith("/") ? endpoint : `/${endpoint}`}`;
  const headers = new Headers(options.headers || {});
  const authHeader = isPublicEndpoint(endpoint) ? null : getAuthorizationHeaderValue();
  if (authHeader && !headers.has("Authorization")) {
    headers.set("Authorization", authHeader);
  }
  if (!headers.has("Content-Type") && options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(url, {
    ...options,
    headers,
  });

  if (shouldAttemptTokenRefresh(endpoint, response.status, options)) {
    const newAccessToken = await refreshAccessToken();
    const retryHeaders = new Headers(options.headers || {});
    retryHeaders.set("Authorization", `Bearer ${newAccessToken}`);
    return downloadApiFile(
      endpoint,
      { ...options, headers: retryHeaders, _retried: true },
      defaultFilename
    );
  }

  if (!response.ok) {
    let message = `Download failed with status ${response.status}`;
    try {
      const errJson = await response.json();
      if (errJson?.message) message = errJson.message;
    } catch {
      // ignore non-json error body
    }
    throw new Error(message);
  }

  const blob = await response.blob();
  if (isCapacitorNative()) {
    await saveAndOpenNativeFile(blob, defaultFilename);
    return;
  }
  const downloadUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = downloadUrl;
  link.download = defaultFilename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(downloadUrl);
}
