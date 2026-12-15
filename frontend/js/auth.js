/**
 * Authentication state handling, persistent student login, token refresh,
 * logout confirmation, and portal route guards.
 */

import { apiRequest } from "./api.js";
import { getAppRoleMode } from "./config.js";
import {
  clearAuthState,
  clearAuthStateAsync,
  getAuthState,
  hasNativeKeystoreBridge,
  hydrateAuthFromNativePreferences,
  setAuthState,
} from "./auth-storage.js";

export {
  clearAuthState,
  getAuthState,
  hasNativeKeystoreBridge,
  hydrateAuthFromNativePreferences,
  setAuthState,
};

export function getPortalHome(role, prefix = "..") {
  return role === "teacher"
    ? `${prefix}/teacher/select-class.html`
    : `${prefix}/student/dashboard.html`;
}

function hasAnyToken(auth) {
  return Boolean(auth && (auth.access || auth.refresh || auth.token));
}

export async function loginTeacher({ username, password }) {
  if (getAppRoleMode() === "student") {
    throw new Error("Teacher login is disabled in EduRank Student. Please use EduRank Teacher.");
  }
  const res = await apiRequest("/auth/teacher/login/", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
  const data = res.data;
  setAuthState({
    token: data.token,
    role: "teacher",
    must_change_password: false,
    user: data.user,
    displayName: data.user.full_name,
  });
  return data;
}

export async function loginStudent({ class_id, division_id, register_number, password }) {
  if (getAppRoleMode() === "teacher") {
    throw new Error("Student login is disabled in EduRank Teacher. Please use EduRank Student.");
  }
  const res = await apiRequest("/auth/student/login/", {
    method: "POST",
    body: JSON.stringify({
      class_id: Number(class_id),
      division_id: Number(division_id),
      register_number,
      password,
    }),
  });
  const data = res.data;
  const sessionState = {
    access: data.access || null,
    refresh: data.refresh || null,
    token: data.token || null,
    role: "student",
    must_change_password: Boolean(data.must_change_password),
    user: data.user,
    displayName: data.user?.full_name || "Student",
  };
  setAuthState(sessionState);

  // Fetch authenticated student profile from /api/students/me/
  try {
    const meRes = await apiRequest("/students/me/");
    if (meRes?.data) {
      sessionState.user = meRes.data;
      sessionState.displayName = meRes.data.full_name || sessionState.displayName;
      sessionState.must_change_password = Boolean(meRes.data.must_change_password);
      setAuthState(sessionState);
    }
  } catch {
    // Non-fatal; login payload already has user profile
  }

  return data;
}

/**
 * Verify a saved student session with the backend (/api/students/me/).
 * Automatically refreshes expired access tokens via apiRequest().
 * Never clears credentials on transient network/offline errors.
 */
export async function verifyStudentSession() {
  const auth = getAuthState();
  if (!hasAnyToken(auth)) {
    return { status: "unauthenticated" };
  }
  if (auth.role && auth.role !== "student") {
    return { status: "other_role", auth };
  }

  try {
    const meRes = await apiRequest("/students/me/");
    const profile = meRes?.data || auth.user;
    const latestAuth = getAuthState() || auth;
    const updatedAuth = {
      ...latestAuth,
      role: "student",
      user: profile,
      displayName: profile?.full_name || latestAuth.displayName || "Student",
      must_change_password: Boolean(profile?.must_change_password),
    };
    setAuthState(updatedAuth);
    return { status: "authenticated", auth: updatedAuth, profile };
  } catch (err) {
    if (err?.isNetworkError) {
      return { status: "offline", auth, error: err };
    }
    if (err?.status === 401 || err?.status === 403 || err?.isAuthExpired) {
      clearAuthState();
      return { status: "unauthenticated", reason: "expired" };
    }
    return { status: "offline", auth, error: err };
  }
}

function showLogoutConfirmModal() {
  return new Promise((resolve) => {
    const existing = document.getElementById("edurank-logout-modal");
    if (existing) existing.remove();

    const overlay = document.createElement("div");
    overlay.id = "edurank-logout-modal";
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    overlay.setAttribute("aria-labelledby", "edurank-logout-title");
    overlay.style.cssText = [
      "position:fixed",
      "inset:0",
      "z-index:99999",
      "display:flex",
      "align-items:center",
      "justify-content:center",
      "padding:1rem",
      "background:rgba(15,23,42,0.55)",
      "backdrop-filter:blur(4px)",
    ].join(";");

    overlay.innerHTML = `
      <div style="width:100%;max-width:360px;background:#ffffff;color:#0f172a;border-radius:16px;padding:1.35rem;box-shadow:0 20px 45px rgba(15,23,42,0.22);font-family:inherit;">
        <h2 id="edurank-logout-title" style="margin:0 0 0.5rem;font-size:1.1rem;font-weight:700;">Sign Out?</h2>
        <p style="margin:0 0 1.25rem;font-size:0.92rem;color:#475569;line-height:1.45;">
          You will be signed out of this device and will need to log in again to view your dashboard and results.
        </p>
        <div style="display:flex;justify-content:flex-end;gap:0.65rem;">
          <button type="button" id="edurank-logout-cancel" style="padding:0.55rem 1rem;border-radius:10px;border:1px solid #cbd5e1;background:#f8fafc;color:#334155;font-weight:600;cursor:pointer;">
            Cancel
          </button>
          <button type="button" id="edurank-logout-confirm" style="padding:0.55rem 1rem;border-radius:10px;border:none;background:#dc2626;color:#ffffff;font-weight:600;cursor:pointer;">
            Sign Out
          </button>
        </div>
      </div>
    `;

    const cleanup = (result) => {
      overlay.remove();
      resolve(result);
    };

    overlay.querySelector("#edurank-logout-cancel").addEventListener("click", () => cleanup(false));
    overlay.querySelector("#edurank-logout-confirm").addEventListener("click", () => cleanup(true));
    overlay.addEventListener("click", (e) => {
      if (e.target === overlay) cleanup(false);
    });

    document.body.appendChild(overlay);
    overlay.querySelector("#edurank-logout-confirm").focus();
  });
}

export async function logoutUser(redirectPath = "../common/login.html", options = {}) {
  const auth = getAuthState();
  const isStudent = auth?.role === "student";

  if (isStudent && !options.skipConfirm) {
    const confirmed = await showLogoutConfirmModal();
    if (!confirmed) return false;
  }

  if (hasAnyToken(auth)) {
    try {
      await apiRequest("/auth/logout/", {
        method: "POST",
        body: JSON.stringify(auth.refresh ? { refresh: auth.refresh } : {}),
      });
    } catch {
      // Clear local session even if token already expired or network unavailable
    }
  }

  await clearAuthStateAsync();
  const target =
    isStudent && redirectPath === "../common/login.html"
      ? "../common/login.html?role=student"
      : redirectPath;
  window.location.href = target;
  return true;
}

export function requireAuth(expectedRole = null, prefix = "..") {
  const appRole = getAppRoleMode();
  if (appRole && expectedRole && appRole !== expectedRole) {
    window.location.href = getPortalHome(appRole, prefix);
    return null;
  }
  const auth = getAuthState();
  if (!hasAnyToken(auth)) {
    window.location.href =
      expectedRole === "teacher"
        ? `${prefix}/teacher/login.html`
        : `${prefix}/common/login.html?role=student`;
    return null;
  }
  if (auth.must_change_password && !window.location.pathname.endsWith("change-password.html")) {
    window.location.href = `${prefix}/common/change-password.html`;
    return null;
  }
  if (expectedRole && auth.role !== expectedRole) {
    window.location.href = getPortalHome(auth.role, prefix);
    return null;
  }
  return auth;
}
