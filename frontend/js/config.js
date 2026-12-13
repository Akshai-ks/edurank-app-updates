/**
 * Centralized API Base URL configuration for EduRank Web & Android WebView.
 * Before production deployment or APK build, set PRODUCTION_API_BASE to your
 * deployed HTTPS Django API URL (e.g. "https://your-domain.com/api"), or inject
 * window.SRMS_API_BASE / <meta name="srms-api-base" content="...">.
 */

// Placeholder for production HTTPS API base URL (e.g. "https://your-service.onrender.com/api").
// Injected automatically during GitHub Actions APK builds via EDURANK_API_BASE / api_base_url.
export const PRODUCTION_API_BASE = "https://edurank-backend-o83i.onrender.com/api";

export function getAppRoleMode() {
  if (typeof window !== "undefined") {
    if (window.EDURANK_APP_ROLE === "student" || window.EDURANK_APP_ROLE === "teacher") {
      return window.EDURANK_APP_ROLE;
    }
    const ua = navigator.userAgent || "";
    const match = ua.match(/EduRankApp\/(student|teacher)/i);
    if (match) {
      return match[1].toLowerCase();
    }
  }
  return null;
}

export function resolveApiBaseUrl() {
  if (typeof window !== "undefined") {
    if (window.SRMS_API_BASE) {
      return String(window.SRMS_API_BASE).replace(/\/+$/, "");
    }
    const meta = document
      .querySelector('meta[name="srms-api-base"]')
      ?.getAttribute("content")
      ?.trim();
    if (meta) {
      return meta.replace(/\/+$/, "");
    }
    const host = window.location?.hostname || "";
    const proto = window.location?.protocol || "";
    // Local HTTP browser development server (e.g. 127.0.0.1:5500) talks to local Django :8000
    if (proto === "http:" && (host === "127.0.0.1" || host === "localhost")) {
      return "http://127.0.0.1:8000/api";
    }
    if (PRODUCTION_API_BASE) {
      return PRODUCTION_API_BASE.replace(/\/+$/, "");
    }
    if (
      proto === "https:" &&
      host &&
      host !== "127.0.0.1" &&
      host !== "localhost" &&
      host !== "appassets.androidplatform.net"
    ) {
      return `${window.location.origin}/api`;
    }
  }
  return PRODUCTION_API_BASE || "http://127.0.0.1:8000/api";
}
