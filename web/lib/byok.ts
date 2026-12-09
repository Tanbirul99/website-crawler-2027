/** The visitor's own LLM key: kept in sessionStorage only (cleared when the tab closes). */

import type { ByokCredentials } from "./api";
import type { LlmProvider } from "./types";

const STORAGE_KEY = "wc-byok";
const PROVIDERS: LlmProvider[] = ["claude", "gemini", "groq"];

export function loadByok(): ByokCredentials | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const value = JSON.parse(raw) as Partial<ByokCredentials>;
    if (value.key && value.provider && PROVIDERS.includes(value.provider)) {
      return { provider: value.provider, key: value.key };
    }
  } catch {
    // Corrupt or blocked storage: treat as no key.
  }
  return null;
}

export function saveByok(credentials: ByokCredentials): void {
  window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(credentials));
  window.dispatchEvent(new Event("wc-byok"));
}

export function clearByok(): void {
  window.sessionStorage.removeItem(STORAGE_KEY);
  window.dispatchEvent(new Event("wc-byok"));
}

export function maskKey(key: string): string {
  return key.length <= 8 ? "••••" : `${key.slice(0, 4)}…${key.slice(-4)}`;
}
