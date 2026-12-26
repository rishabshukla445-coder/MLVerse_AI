"use client";

import { useSyncExternalStore } from "react";

const KEY = "mlverse.auth.v1";

export interface AuthUser {
  id: number;
  email: string;
  display_name: string;
}
export interface AuthState {
  token: string;
  user: AuthUser;
}

let raw: string | null = null;
let cache: AuthState | null = null;
const listeners = new Set<() => void>();

function read(): AuthState | null {
  if (typeof window === "undefined") return null;
  const current = window.localStorage.getItem(KEY);
  if (current !== raw) {
    raw = current;
    try {
      cache = current ? (JSON.parse(current) as AuthState) : null;
    } catch {
      cache = null;
    }
  }
  return cache;
}

function emit() {
  listeners.forEach((l) => l());
}

export function getToken(): string | null {
  return read()?.token ?? null;
}

export function setAuth(state: AuthState) {
  window.localStorage.setItem(KEY, JSON.stringify(state));
  emit();
}

export function clearAuth() {
  window.localStorage.removeItem(KEY);
  emit();
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}

export function useAuth(): AuthState | null {
  return useSyncExternalStore(subscribe, read, () => null);
}