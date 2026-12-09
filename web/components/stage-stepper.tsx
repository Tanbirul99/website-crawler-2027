import { CheckIcon, Loader2Icon } from "lucide-react";

import { cn } from "@/lib/utils";
import type { JobStatus } from "@/lib/types";

const STAGES = [
  { state: "crawling", label: "Crawling & extracting" },
  { state: "building_kb", label: "Building knowledge base" },
  { state: "summarizing", label: "Writing the report" },
] as const;

export function StageStepper({ status }: { status: JobStatus }) {
  const finished = ["completed", "completed_partial", "failed"].includes(status.state);
  const timings = status.timings ?? [];
  const ran = new Set(timings.map((t) => t.stage));
  const activeIndex = STAGES.findIndex((stage) => stage.state === status.state);
  return (
    <ol className="grid gap-2 sm:grid-cols-3" aria-label="Progress">
      {STAGES.map((stage, index) => {
        const done = ran.has(stage.state) && (finished || index < activeIndex);
        const active = !finished && index === activeIndex;
        const skipped = finished && !ran.has(stage.state);
        const timing = timings.find((t) => t.stage === stage.state);
        return (
          <li
            key={stage.state}
            aria-current={active ? "step" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-lg border px-3 py-2 text-sm",
              active && "border-primary/60 bg-primary/5",
              skipped && "opacity-50",
            )}
          >
            <span
              className={cn(
                "grid size-6 shrink-0 place-items-center rounded-full border text-xs",
                done && "bg-primary text-primary-foreground border-primary",
              )}
              aria-hidden="true"
            >
              {done ? (
                <CheckIcon className="size-3.5" />
              ) : active ? (
                <Loader2Icon className="size-3.5 animate-spin" />
              ) : (
                index + 1
              )}
            </span>
            <span className="flex-1">{stage.label}</span>
            {timing && (
              <span className="text-muted-foreground text-xs">
                {(timing.duration_ms / 1000).toFixed(1)} s
              </span>
            )}
            {skipped && <span className="text-muted-foreground text-xs">skipped</span>}
          </li>
        );
      })}
    </ol>
  );
}
