"use client";

import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { getHealth } from "@/lib/api";

type Status =
  | { kind: "checking" }
  | { kind: "waking"; attempt: number }
  | { kind: "online"; version: string }
  | { kind: "offline" };

type ApiStatusProps = {
  /** Delay between attempts. The free API host can take up to a minute to wake up. */
  retryDelayMs?: number;
  maxAttempts?: number;
};

/**
 * Pings the API on mount. This also wakes a sleeping free-tier instance early,
 * so it is ready by the time the visitor submits a URL.
 */
export function ApiStatus({ retryDelayMs = 3_000, maxAttempts = 25 }: ApiStatusProps) {
  const [status, setStatus] = useState<Status>({ kind: "checking" });

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function check(attempt: number) {
      try {
        const health = await getHealth(controller.signal);
        setStatus({ kind: "online", version: health.version });
      } catch {
        if (controller.signal.aborted) return;
        if (attempt >= maxAttempts) {
          setStatus({ kind: "offline" });
          return;
        }
        setStatus({ kind: "waking", attempt });
        timer = setTimeout(() => void check(attempt + 1), retryDelayMs);
      }
    }

    void check(1);

    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [retryDelayMs, maxAttempts]);

  return (
    <div role="status" aria-live="polite" className="flex items-center gap-2 text-sm">
      {status.kind === "checking" && <Badge variant="outline">Checking API…</Badge>}
      {status.kind === "waking" && (
        <Badge variant="secondary">Waking up the server… (free hosting sleeps when idle)</Badge>
      )}
      {status.kind === "online" && <Badge>API online · v{status.version}</Badge>}
      {status.kind === "offline" && (
        <Badge variant="destructive">API offline. Please try again later.</Badge>
      )}
    </div>
  );
}
