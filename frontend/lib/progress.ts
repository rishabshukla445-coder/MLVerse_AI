"use client";

import { useSyncExternalStore } from "react";
import { api } from "@/lib/api/client";
import { getToken } from "@/lib/auth";

const KEY = "mlverse.progress.v1";

export interface ProgressState {
  completed: string[];
  last: { slug: string; title: string; section: string } | null;
  quiz: Record<string, { best: number; total: number }>;
}

const EMPTY: ProgressState = { completed: [], last: null, quiz: {} };
let cache: ProgressState = EMPTY;
let raw: string | null = null;
const listeners = new Set<() => void>();

function read(): ProgressState {
  if (typeof window === "undefined") return EMPTY;
  const current = window.localStorage.getItem(KEY);
  if (current !== raw) {
    raw = current;
    try {
      cache = current ? { ...EMPTY, ...JSON.parse(current) } : EMPTY;
    } catch {
      cache = EMPTY;
    }
  }
  return cache;
}

let pushTimer: ReturnType<typeof setTimeout> | undefined;

function schedulePush() {
  if (!getToken()) return;
  clearTimeout(pushTimer);
  pushTimer = setTimeout(() => {
    const s = read();
    api.putProgress({ completed: s.completed, quiz: s.quiz }).catch(() => undefined);
  }, 600);
}

function write(next: ProgressState, push = true) {
  window.localStorage.setItem(KEY, JSON.stringify(next));
  listeners.forEach((l) => l());
  if (push) schedulePush();
}

/** Merge local progress into the signed-in account and adopt the merged result. */
export async function syncWithServer() {
  if (!getToken()) return;
  const s = read();
  const merged = (await api.putProgress({ completed: s.completed, quiz: s.quiz })).data;
  write({ ...read(), completed: merged.completed, quiz: merged.quiz }, false);
}

export function clearLocalProgress() {
  write(EMPTY, false);
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}

export function useProgress(): ProgressState {
  return useSyncExternalStore(subscribe, read, () => EMPTY);
}

export function markOpened(last: NonNullable<ProgressState["last"]>) {
  const s = read();
  if (s.last?.slug === last.slug) return;
  write({ ...s, last });
}

export function setCompleted(slug: string, done: boolean) {
  const s = read();
  const set = new Set(s.completed);
  if (done) set.add(slug);
  else set.delete(slug);
  write({ ...s, completed: [...set] });
}

export function recordQuiz(slug: string, score: number, total: number) {
  const s = read();
  const prev = s.quiz[slug];
  if (prev && prev.best >= score) return;
  write({ ...s, quiz: { ...s.quiz, [slug]: { best: score, total } } });
}

export function resetProgress() {
  write(EMPTY);
}