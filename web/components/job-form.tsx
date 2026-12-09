"use client";

import { ArrowRightIcon, Loader2Icon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ByokDialog, useByok } from "@/components/byok-dialog";
import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCreateJob } from "@/hooks/use-job";
import { ApiError } from "@/lib/api";
import { checkUrl } from "@/lib/url";
import type { Language, LengthChoice } from "@/lib/types";

const fieldClass = "border-input bg-background h-9 rounded-lg border px-2 text-sm";

export function JobForm() {
  const router = useRouter();
  const byok = useByok();
  const create = useCreateJob();
  const [url, setUrl] = useState("");
  const [urlError, setUrlError] = useState<string | null>(null);
  const [maxPages, setMaxPages] = useState(15);
  const [maxDepth, setMaxDepth] = useState(3);
  const [language, setLanguage] = useState<Language>("en");
  const [length, setLength] = useState<LengthChoice>("auto");
  const [report, setReport] = useState(true);

  function submit(event?: React.FormEvent) {
    event?.preventDefault();
    const check = checkUrl(url);
    if (!check.ok) {
      setUrlError(check.error);
      return;
    }
    setUrlError(null);
    create.mutate(
      {
        body: {
          url: check.url,
          max_pages: maxPages,
          max_depth: maxDepth,
          language,
          length_tier: length,
          generate_report: report,
        },
        byok,
      },
      { onSuccess: (job) => router.push(`/jobs/${job.job_id}`) },
    );
  }

  const apiError = create.error instanceof ApiError ? create.error : null;

  return (
    <form onSubmit={submit} className="grid gap-3" noValidate>
      <Label htmlFor="url" className="sr-only">
        Website address
      </Label>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Input
          id="url"
          inputMode="url"
          autoComplete="url"
          placeholder="example.com"
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          aria-invalid={urlError ? true : undefined}
          aria-describedby={urlError ? "url-error" : undefined}
          className="h-11 text-base"
        />
        <Button type="submit" className="h-11 px-5" disabled={create.isPending}>
          {create.isPending ? <Loader2Icon className="animate-spin" /> : <ArrowRightIcon />}
          Crawl website
        </Button>
      </div>
      {urlError && (
        <p id="url-error" className="text-destructive text-sm">
          {urlError}
        </p>
      )}

      <details className="text-sm">
        <summary className="text-muted-foreground hover:text-foreground w-fit cursor-pointer">
          Advanced options
        </summary>
        <div className="mt-3 grid gap-4 rounded-xl border p-4 sm:grid-cols-2">
          <div className="grid gap-1.5">
            <Label htmlFor="max-pages">Pages to crawl: {maxPages}</Label>
            <input
              id="max-pages"
              type="range"
              min={1}
              max={25}
              value={maxPages}
              onChange={(event) => setMaxPages(Number(event.target.value))}
              className="accent-primary"
            />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="max-depth">Link depth</Label>
            <select
              id="max-depth"
              value={maxDepth}
              onChange={(event) => setMaxDepth(Number(event.target.value))}
              className={fieldClass}
            >
              <option value={0}>Start page only</option>
              <option value={1}>1 click away</option>
              <option value={2}>2 clicks away</option>
              <option value={3}>3 clicks away</option>
            </select>
          </div>
          <fieldset className="grid gap-1.5">
            <legend className="mb-1.5 text-sm font-medium">Report language</legend>
            <div className="flex gap-4">
              {(
                [
                  ["en", "English"],
                  ["bn", "বাংলা (Bangla)"],
                ] as const
              ).map(([value, label]) => (
                <label key={value} className="flex items-center gap-2">
                  <input
                    type="radio"
                    name="language"
                    value={value}
                    checked={language === value}
                    onChange={() => setLanguage(value)}
                    className="accent-primary"
                  />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="grid gap-1.5">
            <Label htmlFor="length">Report length</Label>
            <select
              id="length"
              value={length}
              onChange={(event) => setLength(event.target.value as LengthChoice)}
              className={fieldClass}
            >
              <option value="auto">Automatic</option>
              <option value="brief">Brief (≈1 page)</option>
              <option value="standard">Standard (≈3 pages)</option>
              <option value="extended">Extended (≈5 pages)</option>
            </select>
          </div>
          <label className="flex items-center gap-2 sm:col-span-2">
            <input
              type="checkbox"
              checked={report}
              onChange={(event) => setReport(event.target.checked)}
              className="accent-primary"
            />
            Also write the plain-language report (uses an AI model)
          </label>
        </div>
      </details>

      <div className="flex flex-wrap items-center gap-2">
        <ByokDialog />
        <span className="text-muted-foreground text-xs">
          Optional · for more reports a day than the free quota
        </span>
      </div>

      {apiError && (
        <ErrorNotice
          code={apiError.code}
          message={apiError.message}
          retryAfterS={apiError.retryAfterS}
          onRetry={() => submit()}
        />
      )}
    </form>
  );
}
