/**
 * Reusable Sidebar and Header navigation components with Teacher/Student Profile Menu.
 */

import { apiRequest } from "../api.js";
import { getAuthState, logoutUser } from "../auth.js";
import { mountStudentBottomNav } from "./bottom-nav.js?v=20261207k";

const NAV_ITEMS = {
  teacher: [
    { key: "dashboard", label: "Choose Class & Division", href: "../teacher/select-class.html" },
  ],
  student: [
    { key: "dashboard", label: "Dashboard", href: "../student/dashboard.html" },
    { key: "my-results", label: "My Results", href: "../student/results.html" },
    { key: "my-performance", label: "My Performance", href: "../student/performance.html" },
    { key: "certificates", label: "Certificates", href: "../student/certificates.html" },
    { key: "notifications", label: "Notifications", href: "../student/notifications.html" },
    { key: "profile", label: "My Profile", href: "../common/profile.html" },
    { key: "change-password", label: "Change Password", href: "../common/change-password.html" },
  ],
};

export function renderSidebar(container, { role = "teacher", activeKey = "dashboard" } = {}) {
  const items = NAV_ITEMS[role] || NAV_ITEMS.student;
  const portalLabel = role === "teacher" ? "Teacher Portal" : "Student Portal";

  container.className = "app-sidebar";
  container.setAttribute("aria-label", `${portalLabel} Navigation`);
  container.innerHTML = `
    <div class="sidebar-brand">
      <span class="sidebar-logo" aria-hidden="true">SR</span>
      <div>
        <div class="sidebar-title">School Result System</div>
        <div class="sidebar-subtitle">${portalLabel}</div>
      </div>
    </div>
    <nav class="sidebar-nav">
      ${items
      .map(
        (item) => `
          <a
            href="${item.href}"
            class="sidebar-link ${item.key === activeKey ? "active" : ""}"
            data-nav-key="${item.key}"
          >
            <span>${item.label}</span>
          </a>
        `
      )
      .join("")}
    </nav>
    <div class="sidebar-footer">
      School Result Management System
    </div>
  `;
}

export function renderHeader(container, { pageTitle = "Dashboard", role = "teacher" } = {}) {
  const auth = getAuthState();
  const displayName =
    (auth && auth.displayName) || (role === "teacher" ? "Teacher Account" : "Student Account");
  const roleLabel = role === "teacher" ? "Teacher" : "Student";

  container.className = "app-header";
  container.innerHTML = `
    <div class="header-left">
      <button type="button" class="header-menu-btn" id="sidebar-toggle-btn" aria-label="Toggle navigation">
        &#9776;
      </button>
      <h1 style="margin:0;font-size:1.15rem;">${pageTitle}</h1>
    </div>
    <div class="header-right" style="display:flex;align-items:center;gap:0.75rem;">
      ${role === "student"
      ? `<a href="../student/notifications.html" id="stu-header-bell" aria-label="Notifications" style="position:relative;display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;border-radius:8px;border:1px solid var(--color-border);background:var(--color-surface);color:var(--color-text);text-decoration:none;">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"></path>
                <path d="M13.73 21a2 2 0 0 1-3.46 0"></path>
              </svg>
              <span id="stu-bell-badge" class="hidden" style="position:absolute;top:-5px;right:-5px;min-width:18px;height:18px;padding:0 5px;border-radius:999px;background:#ef4444;color:#fff;font-size:0.7rem;font-weight:700;line-height:18px;text-align:center;">0</span>
            </a>`
      : ""
    }
      <div class="profile-menu" id="header-profile-menu">
        <button type="button" class="profile-trigger" id="profile-menu-btn" aria-expanded="false" aria-haspopup="true">
          <span>${displayName}</span>
          <span class="badge badge-neutral">${roleLabel}</span>
          <span aria-hidden="true">&#9662;</span>
        </button>
        <div class="profile-dropdown hidden" id="profile-dropdown" role="menu">
          <a href="../common/profile.html" class="profile-dropdown-item" role="menuitem">My Profile</a>
          <a href="../common/change-password.html" class="profile-dropdown-item" role="menuitem">Change Password</a>
          <button type="button" class="profile-dropdown-item" id="header-logout-btn" role="menuitem" style="color:var(--color-danger);">
            Sign Out
          </button>
        </div>
      </div>
    </div>
  `;

  const menuBtn = container.querySelector("#profile-menu-btn");
  const dropdown = container.querySelector("#profile-dropdown");

  menuBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    const isHidden = dropdown.classList.toggle("hidden");
    menuBtn.setAttribute("aria-expanded", String(!isHidden));
  });

  document.addEventListener("click", () => {
    if (dropdown && !dropdown.classList.contains("hidden")) {
      dropdown.classList.add("hidden");
      menuBtn?.setAttribute("aria-expanded", "false");
    }
  });

  const logoutBtn = container.querySelector("#header-logout-btn");
  logoutBtn?.addEventListener("click", () => {
    logoutUser("../common/login.html");
  });

  if (role === "student") {
    const bellBadge = container.querySelector("#stu-bell-badge");
    const applyBadge = (unread) => {
      if (bellBadge && unread > 0) {
        bellBadge.textContent = unread > 99 ? "99+" : String(unread);
        bellBadge.classList.remove("hidden");
      }
    };
    let cachedUnread = null;
    try {
      const raw = sessionStorage.getItem("er_unread_notif_cache");
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Date.now() - parsed.ts < 15000) cachedUnread = Number(parsed.unread || 0);
      }
    } catch { }
    if (cachedUnread !== null) {
      applyBadge(cachedUnread);
    } else {
      apiRequest("/notifications/")
        .then((res) => {
          const unread = Number(res?.meta?.unread_count || 0);
          try {
            sessionStorage.setItem("er_unread_notif_cache", JSON.stringify({ unread, ts: Date.now() }));
          } catch { }
          applyBadge(unread);
        })
        .catch(() => {
          // ignore transient badge fetch error
        });
    }
  }
}

export function initAppShell({ role = "teacher", activeKey = "dashboard", pageTitle = "Dashboard" } = {}) {
  const sidebarEl = document.getElementById("app-sidebar");
  const headerEl = document.getElementById("app-header");
  const backdropEl = document.getElementById("sidebar-backdrop");

  if (sidebarEl) {
    renderSidebar(sidebarEl, { role, activeKey });
  }
  if (headerEl) {
    renderHeader(headerEl, { pageTitle, role });
  }

  if (role === "student") {
    if (!document.querySelector('link[href*="bottom-nav.css"]')) {
      const link = document.createElement("link");
      link.rel = "stylesheet";
      link.href = "../css/bottom-nav.css";
      document.head.appendChild(link);
    }
    const bottomKey =
      activeKey === "calendar"
        ? "calendar"
        : activeKey === "subjects"
          ? "subjects"
          : activeKey === "profile"
            ? "profile"
            : activeKey === "dashboard"
              ? "home"
              : "";
    mountStudentBottomNav(bottomKey);
  }

  const toggleBtn = document.getElementById("sidebar-toggle-btn");
  const closeDrawer = () => {
    sidebarEl?.classList.remove("open");
    backdropEl?.classList.remove("open");
  };

  toggleBtn?.addEventListener("click", () => {
    sidebarEl?.classList.toggle("open");
    backdropEl?.classList.toggle("open");
  });

  backdropEl?.addEventListener("click", closeDrawer);
}
