/**
 * Centralized API Base URL configuration for EduRank Web & Android WebView.
 * Before production deployment or APK build, set PRODUCTION_API_BASE to your
 * deployed HTTPS Django API URL (e.g. "https://your-domain.com/api"), or inject
 * window.SRMS_API_BASE / <meta name="srms-api-base" content="...">.
 */

// Placeholder for production HTTPS API base URL (e.g. "https://your-service.onrender.com/api").
// Injected automatically during GitHub Actions APK builds via EDURANK_API_BASE / api_base_url.
export const PRODUCTION_API_BASE = "";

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
    if (PRODUCTION_API_BASE) {
      return PRODUCTION_API_BASE.replace(/\/+$/, "");
    }
    const host = window.location?.hostname || "";
    if (
      window.location?.protocol === "https:" &&
      host &&
      host !== "127.0.0.1" &&
      host !== "localhost" &&
      host !== "appassets.androidplatform.net"
    ) {
      return `${window.location.origin}/api`;
    }
  }
  return "http://127.0.0.1:8000/api";
}
