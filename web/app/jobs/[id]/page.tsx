import type { Metadata } from "next";
import { Suspense } from "react";

import { JobView } from "@/components/job-view";

export const metadata: Metadata = { title: "Job", robots: { index: false } };

async function JobParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <JobView id={id} />;
}

export default function JobPage({ params }: PageProps<"/jobs/[id]">) {
  return (
    <main className="mx-auto w-full max-w-5xl px-4 py-8">
      <Suspense fallback={<p className="text-muted-foreground text-sm">Loading job…</p>}>
        <JobParams params={params} />
      </Suspense>
    </main>
  );
}
