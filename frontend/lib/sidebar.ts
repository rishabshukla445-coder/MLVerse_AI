"use client";

import { useSyncExternalStore } from "react";

const KEY = "mlverse.sidebar.collapsed";
const listeners = new Set<() => void>();

function read(): boolean {
  return typeof window !== "undefined" && window.localStorage.getItem(KEY) === "1";
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}

export function setSidebarCollapsed(value: boolean) {
  window.localStorage.setItem(KEY, value ? "1" : "0");
  listeners.forEach((l) => l());
}

export function useSidebarCollapsed(): boolean {
  return useSyncExternalStore(subscribe, read, () => false);
}