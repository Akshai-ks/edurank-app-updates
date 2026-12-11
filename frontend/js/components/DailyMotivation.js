/**
 * EduRank — Daily Motivation Feature.
 * Deterministic Asia/Kolkata calendar-day quote selection from 105 curated quotes.
 */

import { escapeHtml } from "../ui.js";

export const DAILY_QUOTES = [
  { text: "Don't limit your challenges. Challenge your limits.", author: "Original motivational message" },
  { text: "Dream, dream, dream. Dreams transform into thoughts and thoughts result in action.", author: "A. P. J. Abdul Kalam" },
  { text: "Arise, awake, and stop not until the goal is reached.", author: "Swami Vivekananda" },
  { text: "Education is the most powerful weapon which you can use to change the world.", author: "Nelson Mandela" },
  { text: "The roots of education are bitter, but the fruit is sweet.", author: "Aristotle" },
  { text: "An investment in knowledge pays the best interest.", author: "Benjamin Franklin" },
  { text: "Success is the sum of small efforts, repeated day in and day out.", author: "Robert Collier" },
  { text: "Small daily improvements over time lead to stunning academic results.", author: "Original motivational message" },
  { text: "Consistency turns ordinary preparation into extraordinary performance.", author: "Original motivational message" },
  { text: "Every chapter you master today builds the confidence you carry into the exam hall.", author: "Original motivational message" },
  { text: "Discipline is choosing between what you want now and what you want most.", author: "Original motivational message" },
  { text: "A single focused hour of study is worth more than five distracted hours.", author: "Original motivational message" },
  { text: "Your future self will thank you for the effort you put in today.", author: "Original motivational message" },
  { text: "Failure is simply the opportunity to begin again, this time more intelligently.", author: "Henry Ford" },
  { text: "It always seems impossible until it's done.", author: "Nelson Mandela" },
  { text: "Believe you can and you're halfway there.", author: "Theodore Roosevelt" },
  { text: "Genius is one percent inspiration and ninety-nine percent perspiration.", author: "Thomas Edison" },
  { text: "There is no substitute for hard work.", author: "Thomas Edison" },
  { text: "The secret of getting ahead is getting started.", author: "Mark Twain" },
  { text: "You don't have to be great to start, but you have to start to be great.", author: "Zig Ziglar" },
  { text: "Learning never exhausts the mind.", author: "Leonardo da Vinci" },
  { text: "Live as if you were to die tomorrow. Learn as if you were to live forever.", author: "Mahatma Gandhi" },
  { text: "Education is not preparation for life; education is life itself.", author: "John Dewey" },
  { text: "The beautiful thing about learning is that no one can take it away from you.", author: "B. B. King" },
  { text: "Strive for progress, not perfection.", author: "Original motivational message" },
  { text: "Mistakes are proof that you are trying and learning.", author: "Original motivational message" },
  { text: "Prepare today with calm focus so you can write tomorrow with quiet confidence.", author: "Original motivational message" },
  { text: "Your marks reflect a moment in time; your character and curiosity define your future.", author: "Original motivational message" },
  { text: "Hard work beats talent when talent doesn't work hard.", author: "Tim Notke" },
  { text: "Excellence is not a singular act, but a habit.", author: "Aristotle" },
  { text: "Don't watch the clock; do what it does. Keep going.", author: "Sam Levenson" },
  { text: "Start where you are. Use what you have. Do what you can.", author: "Arthur Ashe" },
  { text: "The future belongs to those who believe in the beauty of their dreams.", author: "Eleanor Roosevelt" },
  { text: "In the middle of difficulty lies opportunity.", author: "Albert Einstein" },
  { text: "Education is the passport to the future, for tomorrow belongs to those who prepare for it today.", author: "Malcolm X" },
  { text: "Doubt kills more dreams than failure ever will.", author: "Suzy Kassem" },
  { text: "Nothing will work unless you do.", author: "Maya Angelou" },
  { text: "A little progress each day adds up to big results.", author: "Original motivational message" },
  { text: "Read, revise, reflect, and rise stronger every week.", author: "Original motivational message" },
  { text: "Good notes today save hours of stress before examinations.", author: "Original motivational message" },
  { text: "When you feel like quitting, remember why you started.", author: "Original motivational message" },
  { text: "Confidence comes from preparation, not from luck.", author: "Original motivational message" },
  { text: "Take pride in every honest step forward in your studies.", author: "Original motivational message" },
  { text: "Difficult subjects become easier the moment you stop avoiding them.", author: "Original motivational message" },
  { text: "Time is the coin of your student life; spend it on what builds your mind.", author: "Original motivational message" },
  { text: "Be stronger than your strongest excuse.", author: "Original motivational message" },
  { text: "Success doesn't come from what you do occasionally; it comes from what you do consistently.", author: "Marie Forleo" },
  { text: "You are capable of more than you know.", author: "Original motivational message" },
  { text: "One page at a time, one concept at a time, one exam at a time.", author: "Original motivational message" },
  { text: "Keep your eyes on your own growth, not on someone else's pace.", author: "Original motivational message" },
  { text: "Patience and persistence conquer the toughest syllabus.", author: "Original motivational message" },
  { text: "A clear mind and steady routine outlast last-minute panic.", author: "Original motivational message" },
  { text: "Ask questions boldly; curiosity is the engine of achievement.", author: "Original motivational message" },
  { text: "Every expert was once a beginner who refused to give up.", author: "Original motivational message" },
  { text: "Respect your study schedule, and your goals will respect your effort.", author: "Original motivational message" },
  { text: "Turn setbacks into study plans, not excuses.", author: "Original motivational message" },
  { text: "Great achievements begin with quiet mornings and sincere effort.", author: "Original motivational message" },
  { text: "Focus on understanding the 'why', and the marks will follow naturally.", author: "Original motivational message" },
  { text: "Your potential is limitless when paired with daily discipline.", author: "Original motivational message" },
  { text: "Let your dedication speak louder than your doubts.", author: "Original motivational message" },
  { text: "True learning begins when you are willing to practice what feels hard.", author: "Original motivational message" },
  { text: "Organize your time today so tomorrow feels effortless.", author: "Original motivational message" },
  { text: "Never underestimate the power of steady, honest preparation.", author: "Original motivational message" },
  { text: "A setback in one test is only a lesson for the next.", author: "Original motivational message" },
  { text: "Stay humble when you succeed, and stay determined when you fall short.", author: "Original motivational message" },
  { text: "Knowledge grows when shared and practiced.", author: "Original motivational message" },
  { text: "Make today's study session count.", author: "Original motivational message" },
  { text: "Perseverance is failing nineteen times and succeeding the twentieth.", author: "Julie Andrews" },
  { text: "Action is the foundational key to all success.", author: "Pablo Picasso" },
  { text: "The best way to predict your future is to create it.", author: "Abraham Lincoln" },
  { text: "Well begun is half done.", author: "Aristotle" },
  { text: "Knowledge is power.", author: "Francis Bacon" },
  { text: "Self-belief and hard work will always earn you success.", author: "Virat Kohli" },
  { text: "If you want to shine like a sun, first burn like a sun.", author: "A. P. J. Abdul Kalam" },
  { text: "All power is within you; you can do anything and everything.", author: "Swami Vivekananda" },
  { text: "Strength does not come from physical capacity. It comes from an indomitable will.", author: "Mahatma Gandhi" },
  { text: "Try not to become a person of success, but rather try to become a person of value.", author: "Albert Einstein" },
  { text: "What we learn with pleasure we never forget.", author: "Alfred Mercier" },
  { text: "The expert in anything was once a beginner.", author: "Helen Hayes" },
  { text: "Quality is not an act, it is a habit.", author: "Aristotle" },
  { text: "Do the hard things while they are easy and do the great things while they are small.", author: "Lao Tzu" },
  { text: "A journey of a thousand miles begins with a single step.", author: "Lao Tzu" },
  { text: "Fall seven times, stand up eight.", author: "Japanese Proverb" },
  { text: "Fortune favors the prepared mind.", author: "Louis Pasteur" },
  { text: "Practice makes progress.", author: "Original motivational message" },
  { text: "Calm preparation is the key to performing well under exam pressure.", author: "Original motivational message" },
  { text: "Revision is where short-term memory becomes lasting mastery.", author: "Original motivational message" },
  { text: "Protect your study hours from distractions.", author: "Original motivational message" },
  { text: "Today's effort is tomorrow's achievement.", author: "Original motivational message" },
  { text: "Aim high, stay grounded, and keep learning.", author: "Original motivational message" },
  { text: "You don't need to know everything today; you just need to learn something today.", author: "Original motivational message" },
  { text: "Believe in the hours you have invested.", author: "Original motivational message" },
  { text: "Every solved problem sharpens your mind for the next challenge.", author: "Original motivational message" },
  { text: "Greatness is built in quiet moments when nobody is watching.", author: "Original motivational message" },
  { text: "Stay curious, stay disciplined, and trust your preparation.", author: "Original motivational message" },
  { text: "Write neatly, think clearly, and give every question your best effort.", author: "Original motivational message" },
  { text: "Your attitude determines your direction.", author: "Original motivational message" },
  { text: "Don't compare your Chapter 1 to someone else's Chapter 20.", author: "Original motivational message" },
  { text: "Effort never betrays the student who stays consistent.", author: "Original motivational message" },
  { text: "Learn from yesterday, focus on today, and build for tomorrow.", author: "Original motivational message" },
  { text: "Consistency is the quiet bridge between goals and accomplishment.", author: "Original motivational message" },
  { text: "Keep going — you are closer than you think.", author: "Original motivational message" },
  { text: "Courage is sitting down to study even when the subject feels difficult.", author: "Original motivational message" },
  { text: "Success is built one focused day at a time.", author: "Original motivational message" },
  { text: "Let curiosity lead your learning and discipline guide your habits.", author: "Original motivational message" },
];

export function getKolkataDateString(date = new Date()) {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);
}

export function getDailyQuote(date = new Date()) {
  const dateStr = getKolkataDateString(date);
  const [y, m, d] = dateStr.split("-").map(Number);
  const dayNumber = Math.floor(Date.UTC(y, m - 1, d) / 86400000);
  const index = ((dayNumber % DAILY_QUOTES.length) + DAILY_QUOTES.length) % DAILY_QUOTES.length;
  return {
    dateStr,
    index,
    ...DAILY_QUOTES[index],
  };
}

export function mountDailyMotivation(container, date = new Date()) {
  if (!container) return;
  const quote = getDailyQuote(date);
  const words = quote.text.split(/\s+/);
  const authorDelayMs = Math.min(1400, words.length * 45 + 120);

  const wordSpans = words
    .map(
      (w, idx) =>
        `<span class="dm-word" style="animation-delay:${Math.min(1200, idx * 45)}ms">${escapeHtml(w)}</span>`
    )
    .join(" ");

  container.innerHTML = `
    <article class="dm-card" aria-label="Daily Inspiration">
      <div class="dm-glow" aria-hidden="true"></div>
      <div class="dm-head">
        <span class="dm-label-wrap">
          <span class="dm-sparkle" aria-hidden="true">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2l2.4 7.2L22 12l-7.6 2.8L12 22l-2.4-7.2L2 12l7.6-2.8L12 2z"/></svg>
          </span>
          DAILY INSPIRATION
        </span>
        <span class="dm-date">${escapeHtml(quote.dateStr)}</span>
      </div>
      <blockquote class="dm-quote">&ldquo;${wordSpans}&rdquo;</blockquote>
      <div class="dm-author" style="animation-delay:${authorDelayMs}ms">&mdash; ${escapeHtml(quote.author)}</div>
    </article>
  `;
}
