/**
 * Shared Teacher Portal helper for auth, class/division state, and header rendering.
 */

import { apiRequest } from "./api.js";
import { getAuthState, logoutUser, requireAuth } from "./auth.js";
import { escapeHtml } from "./ui.js";

const SELECTED_CLASS_KEY = "srms_selected_class";

export function requireTeacherAuth() {
  return requireAuth("teacher", "..");
}

export function saveSelectedClass(classId, divisionId) {
  sessionStorage.setItem(
    SELECTED_CLASS_KEY,
    JSON.stringify({ classId: Number(classId), divisionId: Number(divisionId) })
  );
}

export function clearSelectedClass() {
  sessionStorage.removeItem(SELECTED_CLASS_KEY);
}

export function getSelectedClass() {
  const params = new URLSearchParams(window.location.search);
  let classId = params.get("class_id");
  let divisionId = params.get("division_id");

  if (!classId || !divisionId) {
    try {
      const saved = JSON.parse(sessionStorage.getItem(SELECTED_CLASS_KEY) || "null");
      if (saved?.classId && saved?.divisionId) {
        classId = saved.classId;
        divisionId = saved.divisionId;
      }
    } catch {
      // ignore
    }
  }

  if (!classId || !divisionId) {
    window.location.href = "./select-class.html";
    return null;
  }

  saveSelectedClass(classId, divisionId);
  return { classId: Number(classId), divisionId: Number(divisionId) };
}

export function renderTeacherTopbar({ classContext = null } = {}) {
  const el = document.getElementById("t-topbar");
  if (!el) return;
  const auth = getAuthState();
  const name = auth?.displayName || auth?.user?.full_name || "Teacher";

  el.className = "t-topbar";
  el.innerHTML = `
    <div class="t-topbar-inner">
      <a href="./select-class.html" class="t-brand">
        <span class="t-logo">VB</span>
        <div>
          <div style="font-weight:700;font-size:0.95rem;line-height:1.2;">Vivekodayam Boys Higher Secondary School</div>
          <div style="font-size:0.75rem;color:#cbd5e1;">Teacher Portal &middot; ${name}</div>
        </div>
      </a>
      <div class="t-top-actions">
        ${
          classContext
            ? `<a href="./class-home.html?class_id=${classContext.classId}&division_id=${classContext.divisionId}" class="t-top-btn">Class Home</a>
               <a href="./select-class.html" class="t-top-btn">Change Class</a>`
            : ""
        }
        <div class="t-notif-wrap">
          <button type="button" id="t-notif-btn" class="t-notif-bell" aria-label="Notifications" aria-expanded="false">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"></path>
              <path d="M13.73 21a2 2 0 0 1-3.46 0"></path>
            </svg>
            <span id="t-notif-badge" class="t-notif-badge" style="display:none;">0</span>
          </button>
          <div id="t-notif-panel" class="t-notif-panel" style="display:none;" role="dialog" aria-label="Teacher Notifications">
            <div class="t-notif-head">
              <h3 class="t-notif-title">Notifications</h3>
              <button type="button" id="t-notif-markall" class="t-notif-markall" style="display:none;">Mark all as read</button>
            </div>
            <div id="t-notif-list" class="t-notif-list">
              <div class="t-notif-empty">Loading notifications…</div>
            </div>
          </div>
        </div>
        <button type="button" id="t-logout-btn" class="t-top-btn">Logout</button>
      </div>
    </div>
  `;

  document.getElementById("t-logout-btn")?.addEventListener("click", () => {
    clearSelectedClass();
    logoutUser("./login.html");
  });

  initNotificationBell();
}

async function initNotificationBell() {
  const bellBtn = document.getElementById("t-notif-btn");
  const badge = document.getElementById("t-notif-badge");
  const panel = document.getElementById("t-notif-panel");
  const listEl = document.getElementById("t-notif-list");
  const markAllBtn = document.getElementById("t-notif-markall");
  if (!bellBtn || !panel || !listEl) return;

  let notifications = [];
  let unreadCount = 0;

  function updateBadge(count) {
    unreadCount = Math.max(0, Number(count) || 0);
    if (unreadCount > 0) {
      badge.textContent = unreadCount > 99 ? "99+" : String(unreadCount);
      badge.style.display = "inline-block";
      markAllBtn.style.display = "inline-block";
    } else {
      badge.style.display = "none";
      markAllBtn.style.display = "none";
    }
  }

  function formatDateTime(iso) {
    if (!iso) return "";
    try {
      return new Date(iso).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return iso;
    }
  }

  function renderList() {
    if (!notifications.length) {
      listEl.innerHTML = `
        <div class="t-notif-empty">
          <strong>No notifications yet.</strong><br>
          Announcements and instructions from the Principal will appear here.
        </div>
      `;
      return;
    }

    listEl.innerHTML = notifications
      .map(
        (n) => `
        <div class="t-notif-item ${n.is_read ? "is-read" : "is-unread"}" data-notif-id="${n.id}">
          <div class="t-notif-item-top">
            <div class="t-notif-item-title">
              ${n.is_read ? "" : '<span class="t-notif-dot" aria-hidden="true"></span>'}
              <span>${escapeHtml(n.title)}</span>
            </div>
            ${
              n.is_read
                ? ""
                : `<button type="button" class="t-notif-read-btn" data-read-id="${n.id}">Mark read</button>`
            }
          </div>
          <p class="t-notif-item-msg">${escapeHtml(n.message)}</p>
          <div class="t-notif-item-meta">
            <span>${escapeHtml(n.sender_name || "School Administration")}</span>
            <span>${escapeHtml(formatDateTime(n.created_at))}</span>
          </div>
        </div>
      `
      )
      .join("");

    listEl.querySelectorAll("[data-read-id]").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        const id = btn.dataset.readId;
        try {
          const res = await apiRequest(`/notifications/${encodeURIComponent(id)}/teacher-read/`, {
            method: "POST",
          });
          notifications = notifications.map((item) =>
            String(item.id) === String(id) ? { ...item, is_read: true } : item
          );
          updateBadge(res.data?.unread_count ?? unreadCount - 1);
          renderList();
        } catch {
          // ignore transient error
        }
      });
    });
  }

  async function fetchInbox() {
    try {
      const res = await apiRequest("/notifications/teacher-inbox/");
      notifications = Array.isArray(res.data) ? res.data : [];
      updateBadge(res.meta?.unread_count ?? 0);
      renderList();
    } catch {
      listEl.innerHTML = `<div class="t-notif-empty">Unable to load notifications right now.</div>`;
    }
  }

  bellBtn.addEventListener("click", async (e) => {
    e.stopPropagation();
    const isOpen = panel.style.display !== "none";
    if (isOpen) {
      panel.style.display = "none";
      bellBtn.setAttribute("aria-expanded", "false");
    } else {
      panel.style.display = "flex";
      bellBtn.setAttribute("aria-expanded", "true");
      await fetchInbox();
    }
  });

  markAllBtn?.addEventListener("click", async (e) => {
    e.stopPropagation();
    try {
      await apiRequest("/notifications/teacher-read-all/", { method: "POST" });
      notifications = notifications.map((item) => ({ ...item, is_read: true }));
      updateBadge(0);
      renderList();
    } catch {
      // ignore
    }
  });

  document.addEventListener("click", (e) => {
    if (!panel.contains(e.target) && !bellBtn.contains(e.target)) {
      panel.style.display = "none";
      bellBtn.setAttribute("aria-expanded", "false");
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && panel.style.display !== "none") {
      panel.style.display = "none";
      bellBtn.setAttribute("aria-expanded", "false");
    }
  });

  fetchInbox();
}
