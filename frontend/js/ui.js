/**
 * Shared UI helpers: HTML escaping, alert banners, and confirmation dialogs.
 */

export function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function showAlert(container, message, type = "info") {
  if (!container) return;
  const cls =
    type === "success"
      ? "alert-success"
      : type === "error"
      ? "alert-error"
      : "alert-info";
  container.className = `alert ${cls}`;
  container.textContent = message;
  container.classList.remove("hidden");
}

export function hideAlert(container) {
  if (!container) return;
  container.classList.add("hidden");
}

export function confirmAction(message) {
  return window.confirm(message);
}
