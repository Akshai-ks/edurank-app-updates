/**
 * Fixed 4-item bottom navigation bar for the Student Portal.
 * Items: Home, Calendar, Subjects, Profile.
 */

export function mountStudentBottomNav(activeKey = "home") {
  if (!document.querySelector('link[href*="bottom-nav.css"]')) {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "../css/bottom-nav.css?v=20261207k";
    document.head.appendChild(link);
  }

  document.body.classList.add("has-student-bottom-nav");

  const existing = document.getElementById("student-bottom-nav");
  if (existing) {
    existing.querySelectorAll("[data-bottom-nav]").forEach((el) => {
      const isActive = el.dataset.bottomNav === activeKey;
      el.classList.toggle("is-active", isActive);
      if (isActive) {
        el.setAttribute("aria-current", "page");
      } else {
        el.removeAttribute("aria-current");
      }
    });
    return;
  }

  const nav = document.createElement("nav");
  nav.id = "student-bottom-nav";
  nav.className = "student-bottom-nav";
  nav.setAttribute("aria-label", "Student Bottom Navigation");

  const items = [
    {
      key: "home",
      label: "Home",
      href: "../student/dashboard.html",
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h4v-6h4v6h4a1 1 0 0 0 1-1V9.5"/></svg>',
    },
    {
      key: "calendar",
      label: "Calendar",
      href: "../student/calendar.html",
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="18" rx="3"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',
    },
    {
      key: "subjects",
      label: "Subjects",
      href: "../student/subjects.html",
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>',
    },
    {
      key: "profile",
      label: "Profile",
      href: "../common/profile.html",
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    },
  ];

  nav.innerHTML = `
    <div class="student-bottom-nav-list">
      ${items
        .map(
          (item) => `
        <a
          href="${item.href}"
          class="student-bottom-nav-item ${item.key === activeKey ? "is-active" : ""}"
          data-bottom-nav="${item.key}"
          ${item.key === activeKey ? 'aria-current="page"' : ""}
        >
          ${item.icon}
          <span>${item.label}</span>
        </a>
      `
        )
        .join("")}
    </div>
  `;

  document.body.appendChild(nav);
}
