/**
 * EduRank — Cinematic Daily Tear-Off Calendar Animation.
 * Uses Asia/Kolkata timezone for accurate weekday, day, month, year,
 * and handles month/year/leap-year transitions cleanly.
 * Plays at most once per calendar day per authenticated student.
 */

import { apiRequest } from "../api.js";
import { escapeHtml } from "../ui.js";

let isRevealPlaying = false;

const WEEKDAYS = ["SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY"];
const MONTHS = [
  "JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE",
  "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER",
];

function getKolkataDateParts(isoDateStr = null) {
  let y, m, d;
  if (isoDateStr && /^\d{4}-\d{2}-\d{2}$/.test(isoDateStr)) {
    [y, m, d] = isoDateStr.split("-").map(Number);
  } else {
    const iso = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Kolkata",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(new Date());
    [y, m, d] = iso.split("-").map(Number);
  }

  const utcDate = new Date(Date.UTC(y, m - 1, d));
  const prevUtcDate = new Date(Date.UTC(y, m - 1, d - 1));

  const formatParts = (dt) => ({
    iso: dt.toISOString().slice(0, 10),
    weekday: WEEKDAYS[dt.getUTCDay()],
    day: String(dt.getUTCDate()).padStart(2, "0"),
    month: MONTHS[dt.getUTCMonth()],
    year: String(dt.getUTCFullYear()),
  });

  return {
    today: formatParts(utcDate),
    yesterday: formatParts(prevUtcDate),
  };
}

function getScopedStorageKey(registerNumber) {
  return `edurank_cal_reveal_${String(registerNumber || "student").trim()}`;
}

async function markCompletedOnBackend(registerNumber, todayIso) {
  try {
    localStorage.setItem(getScopedStorageKey(registerNumber), todayIso);
  } catch {
    // ignore storage quota errors
  }
  try {
    await apiRequest("/auth/student/calendar-reveal/", { method: "POST" });
  } catch {
    // non-fatal if offline/transient; localStorage still prevents same-day replay
  }
}

export function playDailyTearOffCalendar({
  registerNumber,
  dailyRevealMeta = null,
} = {}) {
  if (isRevealPlaying) return;

  const { today, yesterday } = getKolkataDateParts(dailyRevealMeta?.today_ist || null);

  // Check both backend persistence and scoped localStorage
  if (dailyRevealMeta && dailyRevealMeta.should_play === false) {
    try {
      localStorage.setItem(getScopedStorageKey(registerNumber), today.iso);
    } catch {
      // ignore
    }
    return;
  }

  try {
    if (localStorage.getItem(getScopedStorageKey(registerNumber)) === today.iso) {
      return;
    }
  } catch {
    // ignore
  }

  const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
  if (reducedMotion) {
    markCompletedOnBackend(registerNumber, today.iso);
    return;
  }

  isRevealPlaying = true;
  const appShell = document.querySelector(".app-shell");
  if (appShell) appShell.style.visibility = "hidden";

  const overlay = document.createElement("div");
  overlay.className = "dtc-overlay";
  overlay.setAttribute("role", "dialog");
  overlay.setAttribute("aria-modal", "true");
  overlay.setAttribute("aria-label", "Daily Calendar Reveal");

  overlay.innerHTML = `
    <button type="button" class="dtc-skip-btn">Skip &rarr;</button>
    <div class="dtc-desk-wrap">
      <div class="dtc-binding">
        <span class="dtc-ring" aria-hidden="true"></span>
        <span class="dtc-binding-title">DAILY CALENDAR</span>
        <span class="dtc-ring" aria-hidden="true"></span>
      </div>
      <div class="dtc-pages-stack">
        <!-- New Page (Today) -->
        <div class="dtc-page dtc-page-new" id="dtc-new-page">
          <div class="dtc-perforation" aria-hidden="true"></div>
          <div class="dtc-kicker">A NEW DAY, A NEW OPPORTUNITY</div>
          <div>
            <div class="dtc-weekday">${escapeHtml(today.weekday)}</div>
            <div class="dtc-day-num">${escapeHtml(today.day)}</div>
            <div class="dtc-month">${escapeHtml(today.month)}</div>
            <div class="dtc-year">${escapeHtml(today.year)}</div>
          </div>
          <div class="dtc-footer-msg">Make today count!</div>
        </div>

        <!-- Old Page (Yesterday) -->
        <div class="dtc-page dtc-page-old is-hanging" id="dtc-old-page">
          <svg class="dtc-torn-edge" viewBox="0 0 340 14" preserveAspectRatio="none" aria-hidden="true">
            <polygon fill="#fdfaf2" points="0,14 0,4 16,10 32,2 48,11 66,3 84,10 102,2 120,9 140,3 158,11 176,2 196,10 214,3 234,11 252,2 272,10 292,3 312,10 328,4 340,9 340,14"/>
          </svg>
          <div class="dtc-perforation" aria-hidden="true"></div>
          <div class="dtc-kicker">YESTERDAY</div>
          <div>
            <div class="dtc-weekday">${escapeHtml(yesterday.weekday)}</div>
            <div class="dtc-day-num">${escapeHtml(yesterday.day)}</div>
            <div class="dtc-month">${escapeHtml(yesterday.month)}</div>
            <div class="dtc-year">${escapeHtml(yesterday.year)}</div>
          </div>
          <div class="dtc-footer-msg">Another day of learning completed</div>
        </div>
      </div>
    </div>
  `;

  document.body.appendChild(overlay);

  const timers = [];
  let finished = false;

  const finishReveal = () => {
    if (finished) return;
    finished = true;
    timers.forEach((t) => clearTimeout(t));
    window.removeEventListener("keydown", onKeyDown);
    markCompletedOnBackend(registerNumber, today.iso);

    overlay.classList.add("is-leaving");
    setTimeout(() => {
      overlay.remove();
      if (appShell) appShell.style.visibility = "";
      isRevealPlaying = false;
    }, 420);
  };

  const onKeyDown = (e) => {
    if (e.key === "Escape") finishReveal();
  };
  window.addEventListener("keydown", onKeyDown);

  overlay.querySelector(".dtc-skip-btn")?.addEventListener("click", finishReveal);

  requestAnimationFrame(() => overlay.classList.add("is-visible"));

  const oldPage = overlay.querySelector("#dtc-old-page");
  const newPage = overlay.querySelector("#dtc-new-page");

  // Stage A -> Stage B (Paper begins tearing)
  timers.push(
    setTimeout(() => {
      oldPage?.classList.remove("is-hanging");
      oldPage?.classList.add("is-tearing");
    }, 900)
  );

  // Stage C (Old page falls away) & Stage D (New date glows)
  timers.push(
    setTimeout(() => {
      oldPage?.classList.remove("is-tearing");
      oldPage?.classList.add("is-falling");
      newPage?.classList.add("is-glowing");
    }, 2150)
  );

  // Hold today's fresh page briefly, then transition to dashboard (~4.8s total)
  timers.push(setTimeout(finishReveal, 4800));

  // Hard failsafe so dashboard can never be blocked
  timers.push(setTimeout(finishReveal, 6500));
}
