/** Pure helpers for building lesson and review sessions. */
import type { Progress } from './db';
import { BURNED } from './srs';

export interface Settings {
  newPerDay: number;
  batchSize: number;
  /** No new lessons while more reviews than this are waiting. */
  backlogLimit: number;
  /** Epoch ms when vacation mode started, or null. */
  vacationSince: number | null;
  lastBackupAt: number | null;
}

export const DEFAULT_SETTINGS: Settings = {
  newPerDay: 10,
  batchSize: 5,
  backlogLimit: 100,
  vacationSince: null,
  lastBackupAt: null
};

export function startOfDay(ts: number): number {
  const d = new Date(ts);
  d.setHours(0, 0, 0, 0);
  return d.getTime();
}

export function dueFrames(progress: Iterable<Progress>, now: number): number[] {
  const due: number[] = [];
  for (const p of progress) {
    if (p.stage > 0 && p.stage < BURNED && p.nextReview !== null && p.nextReview <= now) due.push(p.frame);
  }
  return due;
}

/** How many new kanji can still be started today. */
export function lessonsLeftToday(
  progress: Map<number, Progress>,
  settings: Settings,
  dueCount: number,
  total: number,
  now: number
): number {
  if (settings.vacationSince !== null || dueCount > settings.backlogLimit) return 0;
  const today = startOfDay(now);
  let startedToday = 0;
  for (const p of progress.values()) if (p.unlockedAt >= today) startedToday++;
  return Math.max(0, Math.min(settings.newPerDay - startedToday, total - progress.size));
}

/** The next `count` frames in book order that have not been started. */
export function nextLessonFrames(progress: Map<number, Progress>, count: number, total: number): number[] {
  const out: number[] = [];
  for (let f = 1; f <= total && out.length < count; f++) if (!progress.has(f)) out.push(f);
  return out;
}

/** Reviews due per day for the next `days` days; day 0 includes everything overdue. */
export function forecast(progress: Iterable<Progress>, now: number, days = 7): number[] {
  const counts = new Array(days).fill(0);
  const today = startOfDay(now);
  for (const p of progress) {
    if (p.nextReview === null || p.stage <= 0 || p.stage >= BURNED) continue;
    const day = Math.max(0, Math.floor((startOfDay(p.nextReview) - today) / 86_400_000));
    if (day < days) counts[day]++;
  }
  return counts;
}

/**
 * Reviews due in each hour (0–23) of the day `dayOffset` days from today.
 * On today, everything already overdue counts in the current hour.
 */
export function hourlyForecast(progress: Iterable<Progress>, now: number, dayOffset: number): number[] {
  const counts = new Array(24).fill(0);
  const day = new Date(startOfDay(now));
  day.setDate(day.getDate() + dayOffset);
  const start = day.getTime();
  day.setDate(day.getDate() + 1);
  const end = day.getTime();
  for (const p of progress) {
    if (p.nextReview === null || p.stage <= 0 || p.stage >= BURNED) continue;
    const at = dayOffset === 0 ? Math.max(p.nextReview, now) : p.nextReview;
    if (at >= start && at < end) counts[new Date(at).getHours()]++;
  }
  return counts;
}

export function shuffle<T>(items: T[], random = Math.random): T[] {
  const a = [...items];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/**
 * Wrong kanji to show next to the right one. Look-alikes make the best test: kanji
 * that share parts with the answer score highest, then kanji you have already met,
 * then neighbours in the book (RTK groups kanji by shared parts). A little randomness
 * keeps the same set from coming back every time.
 */
export function pickLookalikes(
  frame: number,
  partsOf: (frame: number) => string[],
  started: Set<number>,
  total: number,
  count: number,
  random = Math.random
): number[] {
  const parts = new Set(partsOf(frame));
  const scored: [number, number][] = [];
  for (let f = 1; f <= total; f++) {
    if (f === frame) continue;
    let shared = 0;
    for (const p of partsOf(f)) if (parts.has(p)) shared++;
    const score =
      Math.min(shared, 4) * 2 + (started.has(f) ? 3 : 0) + (Math.abs(f - frame) <= 50 ? 1 : 0) + random() * 2.5;
    scored.push([score, f]);
  }
  scored.sort((a, b) => b[0] - a[0]);
  return scored.slice(0, count).map(([, f]) => f);
}
