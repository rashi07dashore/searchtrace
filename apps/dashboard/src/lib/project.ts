"use client";

import { useSyncExternalStore } from "react";

const KEY = "searchtrace.project";
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("storage", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

/** The project chosen in the header. An empty string means all projects. */
export function useProject(): string {
  return useSyncExternalStore(
    subscribe,
    () => window.localStorage.getItem(KEY) ?? "",
    () => "",
  );
}

export function chooseProject(id: string) {
  window.localStorage.setItem(KEY, id);
  listeners.forEach((listener) => listener());
}
