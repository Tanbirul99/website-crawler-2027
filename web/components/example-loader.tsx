"use client";

import { useQuery } from "@tanstack/react-query";
import { Loader2Icon } from "lucide-react";

import { ErrorNotice } from "@/components/error-notice";
import { ResultView } from "@/components/result-view";
import type { JobResult } from "@/lib/types";

/** Example results are static JSON files; loading them in the browser keeps the HTML small. */
export function ExampleLoader({ slug }: { slug: string }) {
  const example = useQuery({
    queryKey: ["example", slug],
    queryFn: async () => {
      const response = await fetch(`/examples/${slug}.json`);
      if (!response.ok) throw new Error(String(response.status));
      return (await response.json()) as JobResult;
    },
    staleTime: Infinity,
  });
  if (example.error) return <ErrorNotice code="job_not_found" message="This example is missing." />;
  if (!example.data) {
    return (
      <p className="text-muted-foreground flex items-center gap-2 text-sm">
        <Loader2Icon className="size-4 animate-spin" aria-hidden="true" /> Loading example…
      </p>
    );
  }
  return <ResultView result={example.data} />;
}
