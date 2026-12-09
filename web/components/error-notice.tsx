"use client";

import { AlertTriangleIcon } from "lucide-react";
import Link from "next/link";

import { ByokDialog } from "@/components/byok-dialog";
import { Button } from "@/components/ui/button";
import { describeError } from "@/lib/errors";

type Props = {
  code: string;
  message?: string;
  onRetry?: () => void;
  retryAfterS?: number;
};

/** One designed state per error code, with the matching next step. */
export function ErrorNotice({ code, message, onRetry, retryAfterS }: Props) {
  const view = describeError(code);
  return (
    <div
      role="alert"
      className="border-destructive/30 bg-destructive/5 flex gap-3 rounded-xl border p-4 text-sm"
    >
      <AlertTriangleIcon className="text-destructive mt-0.5 size-5 shrink-0" aria-hidden="true" />
      <div className="grid gap-2">
        <p className="font-medium">{view.title}</p>
        <p className="text-muted-foreground">
          {message && message !== view.title ? message : view.hint}
        </p>
        {message && message !== view.hint && <p className="text-muted-foreground">{view.hint}</p>}
        {retryAfterS && (
          <p className="text-muted-foreground">
            Try again in about {Math.ceil(retryAfterS / 60)} minute
            {retryAfterS > 60 ? "s" : ""}.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          {(view.action === "retry" || view.action === "wait") && onRetry && (
            <Button size="sm" onClick={onRetry}>
              Try again
            </Button>
          )}
          {view.action === "byok" && <ByokDialog />}
          {(view.action === "new" || view.action === "retry") && (
            <Button size="sm" variant="outline" nativeButton={false} render={<Link href="/" />}>
              Start a new job
            </Button>
          )}
          <span className="text-muted-foreground self-center text-xs">Error code: {code}</span>
        </div>
      </div>
    </div>
  );
}
