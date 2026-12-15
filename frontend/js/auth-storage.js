/**
 * Secure session storage abstraction for EduRank.
 *
 * - For Students: uses the Android Keystore-backed WebView bridge
 *   (`window.EduRankNativeAuth`) when running inside the Android wrapper,
 *   with a `localStorage` fallback for standard web/WebView environments.
 * - For Teachers: preserves `sessionStorage` behavior.
 * - Never logs tokens or exposes them in URLs.
 */

import {
  getNativePreference,
  isCapacitorNative,
  removeNativePreference,
  setNativePreference,
} from "./capacitor-native.js";
import { getAppRoleMode } from "./config.js";

const TEACHER_SESSION_KEY = "srms_auth_state";
const STUDENT_PERSISTENT_KEY = "edurank_student_session";

function getNativeBridge() {
  const bridge = window.EduRankNativeAuth || window.AndroidAuthBridge;
  if (
    bridge &&
    typeof bridge.getSession === "function" &&
    typeof bridge.setSession === "function" &&
    typeof bridge.clearSession === "function"
  ) {
    return bridge;
  }
  return null;
}

export function hasNativeKeystoreBridge() {
  return Boolean(getNativeBridge());
}

export function getAuthState() {
  try {
    // 1. Check active sessionStorage (teacher or current tab cache)
    const sessionRaw = sessionStorage.getItem(TEACHER_SESSION_KEY);
    if (sessionRaw) {
      const parsed = JSON.parse(sessionRaw);
      if (parsed && typeof parsed === "object") {
        return parsed;
      }
    }

    // 2. Check Android Keystore-backed native bridge for persistent student session
    const bridge = getNativeBridge();
    if (bridge) {
      const nativeRaw = bridge.getSession();
      if (nativeRaw) {
        const parsed = JSON.parse(nativeRaw);
        if (parsed && typeof parsed === "object") {
          return parsed;
        }
      }
    }

    // 3. Fallback to persistent localStorage for student session
    const localRaw = localStorage.getItem(STUDENT_PERSISTENT_KEY);
    if (localRaw) {
      const parsed = JSON.parse(localRaw);
      if (parsed && typeof parsed === "object") {
        return parsed;
      }
    }
  } catch {
    return null;
  }
  return null;
}

export function setAuthState(state) {
  if (!state || typeof state !== "object") {
    clearAuthState();
    return;
  }
  const serialized = JSON.stringify(state);

  if (state.role === "student") {
    const bridge = getNativeBridge();
    if (bridge) {
      try {
        bridge.setSession(serialized);
      } catch {
        // Fallback to localStorage if bridge call fails
        localStorage.setItem(STUDENT_PERSISTENT_KEY, serialized);
      }
      // Keep sessionStorage clean when Keystore bridge is active
      sessionStorage.removeItem(TEACHER_SESSION_KEY);
    } else {
      localStorage.setItem(STUDENT_PERSISTENT_KEY, serialized);
      sessionStorage.removeItem(TEACHER_SESSION_KEY);
    }
    setNativePreference(STUDENT_PERSISTENT_KEY, serialized);
    return;
  }

  // Teacher or other roles: preserve sessionStorage (and persist in Capacitor Preferences on native)
  sessionStorage.setItem(TEACHER_SESSION_KEY, serialized);
  setNativePreference(TEACHER_SESSION_KEY, serialized);
}

export async function hydrateAuthFromNativePreferences() {
  if (!isCapacitorNative() || getAuthState()) {
    return getAuthState();
  }
  const appRole = getAppRoleMode();

  if (appRole !== "teacher") {
    const stuRaw = await getNativePreference(STUDENT_PERSISTENT_KEY);
    if (stuRaw) {
      try {
        const parsed = JSON.parse(stuRaw);
        if (
          parsed &&
          typeof parsed === "object" &&
          parsed.role === "student" &&
          (parsed.access || parsed.refresh || parsed.token)
        ) {
          localStorage.setItem(STUDENT_PERSISTENT_KEY, stuRaw);
          return parsed;
        }
      } catch {
        // ignore malformed
      }
    }
  }

  if (appRole !== "student") {
    const teaRaw = await getNativePreference(TEACHER_SESSION_KEY);
    if (teaRaw) {
      try {
        const parsed = JSON.parse(teaRaw);
        if (
          parsed &&
          typeof parsed === "object" &&
          parsed.role === "teacher" &&
          (parsed.token || parsed.access)
        ) {
          sessionStorage.setItem(TEACHER_SESSION_KEY, teaRaw);
          return parsed;
        }
      } catch {
        // ignore malformed
      }
    }
  }
  return null;
}

export function clearStudentCachedData() {
  try {
    const keysToRemove = [];
    for (let i = 0; i < localStorage.length; i += 1) {
      const k = localStorage.key(i);
      if (k && (k.startsWith("edurank_cache_") || k.startsWith("srms_cache_"))) {
        keysToRemove.push(k);
      }
    }
    keysToRemove.forEach((k) => localStorage.removeItem(k));
  } catch {
    // ignore
  }
  try {
    const swrKeys = [];
    for (let i = 0; i < sessionStorage.length; i++) {
      const k = sessionStorage.key(i);
      if (k && k.startsWith("edurank_swr_")) swrKeys.push(k);
    }
    swrKeys.forEach((k) => sessionStorage.removeItem(k));
  } catch {
    // ignore
  }
}

export function clearAuthState() {
  try {
    sessionStorage.removeItem(TEACHER_SESSION_KEY);
  } catch {
    // ignore
  }
  try {
    localStorage.removeItem(STUDENT_PERSISTENT_KEY);
  } catch {
    // ignore
  }
  const bridge = getNativeBridge();
  if (bridge) {
    try {
      bridge.clearSession();
    } catch {
      // ignore
    }
  }
  clearStudentCachedData();
  removeNativePreference(STUDENT_PERSISTENT_KEY);
  removeNativePreference(TEACHER_SESSION_KEY);
}

export async function clearAuthStateAsync() {
  clearAuthState();
  await Promise.all([
    removeNativePreference(STUDENT_PERSISTENT_KEY),
    removeNativePreference(TEACHER_SESSION_KEY),
  ]);
}
