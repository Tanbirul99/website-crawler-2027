"use client";

import { InfoIcon } from "lucide-react";
import Link from "next/link";

import { ByokDialog } from "@/components/byok-dialog";
import { KbView } from "@/components/kb-view";
import { ReportView } from "@/components/report-view";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { JobResult } from "@/lib/types";

function PartialNotice({ reason }: { reason?: string }) {
  return (
    <div className="mx-auto grid w-full max-w-2xl gap-3 rounded-xl border border-dashed p-6 text-sm">
      <p className="flex items-center gap-2 font-medium">
        <InfoIcon className="size-4" aria-hidden="true" />
        The plain-language report is not available for this job.
      </p>
      <p className="text-muted-foreground">
        {reason ??
          "No report was requested, or the free AI quota is used up right now. The developer knowledge base is complete."}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <ByokDialog />
        <Link href="/#examples" className="text-muted-foreground underline underline-offset-4">
          See example reports
        </Link>
      </div>
    </div>
  );
}

export function ResultView({ result, reason }: { result: JobResult; reason?: string }) {
  const report = result.report ?? null;
  return (
    <Tabs defaultValue={report ? "report" : "kb"} className="gap-6">
      <TabsList className="print:hidden">
        <TabsTrigger value="report">Report</TabsTrigger>
        <TabsTrigger value="kb">Developer KB</TabsTrigger>
      </TabsList>
      <TabsContent value="report">
        {report ? <ReportView report={report} /> : <PartialNotice reason={reason} />}
      </TabsContent>
      <TabsContent value="kb" className="print:hidden">
        <KbView kb={result.kb} />
      </TabsContent>
    </Tabs>
  );
}
