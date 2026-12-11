/**
 * EduRank — Pastel Glassmorphism Calendar (Asia/Kolkata timezone).
 */

import { escapeHtml } from "../ui.js";

const MONTH_NAMES = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

function getKolkataToday() {
  const iso = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
  const [y, m, d] = iso.split("-").map(Number);
  return { iso, year: y, month: m - 1, day: d };
}

function toIsoDate(y, m, d) {
  return `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

export function mountPastelCalendar(container, examinations = []) {
  if (!container) return;

  const today = getKolkataToday();
  let viewYear = today.year;
  let viewMonth = today.month;
  let selectedIso = today.iso;

  // Map examination dates (start_date, end_date, published_at) into event list by YYYY-MM-DD
  const eventsByDate = new Map();
  const addEvent = (iso, label) => {
    if (!iso || iso.length < 10) return;
    const key = iso.slice(0, 10);
    if (!eventsByDate.has(key)) eventsByDate.set(key, []);
    const arr = eventsByDate.get(key);
    if (!arr.includes(label)) arr.push(label);
  };

  examinations.forEach((ex) => {
    const name = ex.examination_name || ex.name || "Examination";
    if (ex.start_date) addEvent(ex.start_date, `${name} (Exam Start)`);
    if (ex.end_date && ex.end_date !== ex.start_date) addEvent(ex.end_date, `${name} (Exam End)`);
    if (ex.published_at) addEvent(ex.published_at, `${name} (Results Published)`);
  });

  function render(animate = false) {
    const firstWeekday = new Date(Date.UTC(viewYear, viewMonth, 1)).getUTCDay();
    const daysInMonth = new Date(Date.UTC(viewYear, viewMonth + 1, 0)).getUTCDate();

    const cells = [];
    for (let i = 0; i < firstWeekday; i++) {
      cells.push('<div class="pc-day is-empty" aria-hidden="true"></div>');
    }
    for (let day = 1; day <= daysInMonth; day++) {
      const iso = toIsoDate(viewYear, viewMonth, day);
      const isToday = iso === today.iso;
      const isSelected = iso === selectedIso;
      const hasEvents = eventsByDate.has(iso);
      const classes = ["pc-day"];
      if (isToday) classes.push("is-today");
      if (isSelected) classes.push("is-selected");
      cells.push(`
        <button
          type="button"
          class="${classes.join(" ")}"
          data-date="${iso}"
          aria-label="${iso}${hasEvents ? ", has school events" : ""}"
          aria-pressed="${isSelected ? "true" : "false"}"
        >
          <span>${day}</span>
          ${hasEvents ? '<span class="pc-event-dot" aria-hidden="true"></span>' : ""}
        </button>
      `);
    }

    const selectedEvents = eventsByDate.get(selectedIso) || [];
    const eventsHtml = selectedEvents.length
      ? selectedEvents
          .map(
            (ev) => `
            <div class="pc-event-item">
              <span class="pc-event-badge" aria-hidden="true"></span>
              <span>${escapeHtml(ev)}</span>
            </div>
          `
          )
          .join("")
      : '<div class="text-xs text-muted">No scheduled examinations on this date.</div>';

    container.innerHTML = `
      <div class="pc-card" role="region" aria-label="Academic Calendar">
        <span class="pc-deco-star s1" aria-hidden="true">✦</span>
        <span class="pc-deco-star s2" aria-hidden="true">✦</span>
        <div class="pc-header">
          <h3 class="pc-month-title">
            <span>${MONTH_NAMES[viewMonth]} ${viewYear}</span>
          </h3>
          <div class="pc-nav-group">
            <button type="button" class="pc-nav-btn" data-nav="prev" aria-label="Previous Month">&lsaquo;</button>
            <button type="button" class="pc-nav-btn" data-nav="next" aria-label="Next Month">&rsaquo;</button>
          </div>
        </div>
        <div class="pc-weekdays" aria-hidden="true">
          <span>Sun</span><span>Mon</span><span>Tue</span><span>Wed</span><span>Thu</span><span>Fri</span><span>Sat</span>
        </div>
        <div class="pc-grid ${animate ? "is-animating" : ""}">${cells.join("")}</div>
        <div class="pc-events-panel">
          <div class="pc-events-date">Selected: ${escapeHtml(selectedIso)} (IST)</div>
          ${eventsHtml}
        </div>
      </div>
    `;

    container.querySelector('[data-nav="prev"]')?.addEventListener("click", () => {
      if (viewMonth === 0) {
        viewMonth = 11;
        viewYear -= 1;
      } else {
        viewMonth -= 1;
      }
      render(true);
    });

    container.querySelector('[data-nav="next"]')?.addEventListener("click", () => {
      if (viewMonth === 11) {
        viewMonth = 0;
        viewYear += 1;
      } else {
        viewMonth += 1;
      }
      render(true);
    });

    container.querySelectorAll(".pc-day[data-date]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedIso = btn.dataset.date;
        render(false);
      });
    });
  }

  render(false);
}
