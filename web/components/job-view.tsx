"use client";

import { Loader2Icon, TriangleAlertIcon } from "lucide-react";
import { useRouter } from "next/navigation";

import { useByok } from "@/components/byok-dialog";
import { ErrorNotice } from "@/components/error-notice";
import { ResultView } from "@/components/result-view";
import { StageStepper } from "@/components/stage-stepper";
import { Badge } from "@/components/ui/badge";
import { useCreateJob, useJob, useResult } from "@/hooks/use-job";
import { ApiError } from "@/lib/api";
import { FINISHED_STATES, type JobStatus } from "@/lib/types";

const STATE_LABELS: Record<JobStatus["state"], string> = {
  queued: "Queued",
  crawling: "Crawling",
  building_kb: "Building knowledge base",
  summarizing: "Writing report",
  completed: "Done",
  completed_partial: "Done (no report)",
  failed: "Failed",
};

function Progress({ status }: { status: JobStatus }) {
  const { pages_done, pages_total_estimate, current_url } = status.progress;
  const share = pages_total_estimate ? Math.min(pages_done / pages_total_estimate, 1) : 0;
  return (
    <div className="grid gap-2 text-sm">
      <div className="flex justify-between gap-2">
        <span>
          {pages_done} of up to {pages_total_estimate} pages
        </span>
        {status.state === "summarizing" && (
          <span className="text-muted-foreground">The AI is reading the pages…</span>
        )}
      </div>
      <div
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={pages_total_estimate}
        aria-valuenow={pages_done}
        aria-label="Pages crawled"
        className="bg-muted h-2 overflow-hidden rounded-full"
      >
        <div className="bg-primary h-full transition-all" style={{ width: `${share * 100}%` }} />
      </div>
      {current_url && (
        <p className="text-muted-foreground truncate text-xs" aria-live="polite">
          {current_url}
        </p>
      )}
    </div>
  );
}

export function JobView({ id }: { id: string }) {
  const router = useRouter();
  const byok = useByok();
  const job = useJob(id);
  const status = job.data;
  const finished = status ? FINISHED_STATES.has(status.state) : false;
  const result = useResult(id, Boolean(status?.result_ready));
  const recreate = useCreateJob();

  function retry() {
    if (!status) return;
    recreate.mutate(
      {
        body: {
          url: status.url,
          max_pages: status.progress.pages_total_estimate || 15,
          max_depth: 3,
          language: "en",
          length_tier: "auto",
          generate_report: true,
        },
        byok,
      },
      { onSuccess: (created) => router.push(`/jobs/${created.job_id}`) },
    );
  }

  if (job.error) {
    const error = job.error instanceof ApiError ? job.error : null;
    return (
      <ErrorNotice
        code={error?.code ?? "network_error"}
        message={error?.message}
        onRetry={() => void job.refetch()}
      />
    );
  }
  if (!status) {
    return (
      <p className="text-muted-foreground flex items-center gap-2 text-sm">
        <Loader2Icon className="size-4 animate-spin" aria-hidden="true" /> Loading job…
      </p>
    );
  }

  const warnings = status.warnings ?? [];
  const reportReason = warnings.find((w) => w.startsWith("The plain-language report"));

  return (
    <div className="grid gap-8">
      <div className="grid gap-4 print:hidden">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto min-w-0 truncate text-xl font-semibold tracking-tight">
            {status.url}
          </h1>
          <Badge
            variant={status.state === "failed" ? "destructive" : finished ? "default" : "secondary"}
          >
            {STATE_LABELS[status.state]}
          </Badge>
        </div>
        <StageStepper status={status} />
        {!finished && <Progress status={status} />}
        {status.error && (
          <ErrorNotice code={status.error.code} message={status.error.message} onRetry={retry} />
        )}
        {recreate.error instanceof ApiError && (
          <ErrorNotice code={recreate.error.code} message={recreate.error.message} />
        )}
        {warnings.length > 0 && (
          <details className="text-sm">
            <summary className="text-muted-foreground hover:text-foreground flex w-fit cursor-pointer items-center gap-2">
              <TriangleAlertIcon className="size-4" aria-hidden="true" />
              {warnings.length} note{warnings.length > 1 ? "s" : ""} from the crawl
            </summary>
            <ul className="text-muted-foreground mt-2 grid list-disc gap-1 pl-5">
              {warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          </details>
        )}
      </div>

      {result.data && <ResultView result={result.data} reason={reportReason} />}
      {result.isLoading && (
        <p className="text-muted-foreground flex items-center gap-2 text-sm">
          <Loader2Icon className="size-4 animate-spin" aria-hidden="true" /> Loading results…
        </p>
      )}
      {result.error instanceof ApiError && (
        <ErrorNotice code={result.error.code} message={result.error.message} />
      )}
    </div>
  );
}
