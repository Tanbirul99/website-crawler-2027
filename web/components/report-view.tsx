"use client";

import { ClockIcon, PrinterIcon, SearchXIcon } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { Claim, Language, Report, ReportSource } from "@/lib/types";

type Labels = Record<string, string>;

const LABELS: Record<Language, Labels> = {
  en: {
    overview: "Overview",
    offerings: "What it offers",
    audience: "Who it is for",
    how_it_works: "How it works",
    pricing: "Pricing",
    contact_and_location: "Contact and location",
    key_facts: "Key facts",
    trust_signals: "Trust signals",
    faq: "Questions and answers",
    not_found: "Not found on the website",
    sources: "Sources",
    minutes: "min read",
    print: "Save as PDF",
  },
  bn: {
    overview: "সংক্ষিপ্ত পরিচিতি",
    offerings: "কী কী দেয়",
    audience: "কাদের জন্য",
    how_it_works: "কীভাবে কাজ করে",
    pricing: "দাম",
    contact_and_location: "যোগাযোগ ও ঠিকানা",
    key_facts: "গুরুত্বপূর্ণ তথ্য",
    trust_signals: "বিশ্বাসযোগ্যতার চিহ্ন",
    faq: "প্রশ্ন ও উত্তর",
    not_found: "ওয়েবসাইটে পাওয়া যায়নি",
    sources: "উৎস",
    minutes: "মিনিটে পড়া যাবে",
    print: "PDF হিসেবে সংরক্ষণ",
  },
};

export const SITE_TYPES: Record<string, string> = {
  saas: "Software / SaaS",
  ecommerce: "Online shop",
  blog_media: "Blog / media",
  docs: "Documentation",
  portfolio_personal: "Personal / portfolio",
  organization_ngo: "Organization / NGO",
  education: "Education",
  local_business: "Local business",
  other: "Website",
};

const CLAIM_SECTIONS = [
  "overview",
  "audience",
  "how_it_works",
  "pricing",
  "contact_and_location",
  "key_facts",
  "trust_signals",
] as const;

export function sourceNumber(id: string): string {
  return id.replace(/^S/i, "");
}

export function Citations({ ids, sources }: { ids: string[]; sources: Map<string, ReportSource> }) {
  return (
    <span className="ml-0.5 inline-flex gap-0.5 align-super text-[0.7em]">
      {ids.map((id) => {
        const source = sources.get(id);
        if (!source) return null;
        return (
          <Tooltip key={id}>
            <TooltipTrigger
              render={
                <a
                  href={source.url}
                  target="_blank"
                  rel="noreferrer nofollow"
                  className="text-primary font-medium hover:underline"
                  aria-label={`Source ${sourceNumber(id)}: ${source.title}`}
                />
              }
            >
              [{sourceNumber(id)}]
            </TooltipTrigger>
            <TooltipContent className="max-w-xs">
              <span className="block font-medium">{source.title}</span>
              <span className="block break-all opacity-80">{source.url}</span>
            </TooltipContent>
          </Tooltip>
        );
      })}
    </span>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="report-section grid gap-3">
      <h2 className="text-xl font-semibold tracking-tight">{title}</h2>
      {children}
    </section>
  );
}

export function ReportView({ report }: { report: Report }) {
  const labels = LABELS[report.language];
  const sources = new Map(report.sources.map((source) => [source.id, source]));
  const claims = (list: Claim[]) => (
    <ul className="grid list-disc gap-2 pl-5">
      {list.map((claim, index) => (
        <li key={index} className="report-item">
          {claim.text}
          <Citations ids={claim.sources} sources={sources} />
        </li>
      ))}
    </ul>
  );

  return (
    <article lang={report.language} className="mx-auto grid w-full max-w-3xl gap-8">
      <header className="grid gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge>{SITE_TYPES[report.site_type] ?? report.site_type}</Badge>
          <Badge variant="outline">
            <ClockIcon aria-hidden="true" />
            {report.meta.reading_minutes} {labels.minutes}
          </Badge>
          <Badge variant="outline" className="capitalize">
            {report.length_tier}
          </Badge>
          <Button
            size="sm"
            variant="outline"
            className="ml-auto print:hidden"
            onClick={() => window.print()}
          >
            <PrinterIcon />
            {labels.print}
          </Button>
        </div>
        <h1 className="text-3xl font-semibold tracking-tight">{report.site_name}</h1>
        <p className="text-muted-foreground text-lg">{report.one_liner}</p>
        <a
          href={report.site_url}
          target="_blank"
          rel="noreferrer"
          className="text-muted-foreground w-fit text-sm break-all underline underline-offset-4"
        >
          {report.site_url}
        </a>
      </header>

      {report.overview.length > 0 && (
        <Section title={labels.overview}>{claims(report.overview)}</Section>
      )}

      {report.offerings.length > 0 && (
        <Section title={labels.offerings}>
          <ul className="grid gap-3 sm:grid-cols-2">
            {report.offerings.map((item, index) => (
              <li key={index} className="report-item bg-card rounded-xl border p-3">
                <p className="font-medium">
                  {item.name}
                  <Citations ids={item.sources} sources={sources} />
                </p>
                <p className="text-muted-foreground text-sm">{item.description}</p>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {CLAIM_SECTIONS.slice(1).map((name) =>
        report[name].length > 0 ? (
          <Section key={name} title={labels[name]}>
            {claims(report[name])}
          </Section>
        ) : null,
      )}

      {report.faq.length > 0 && (
        <Section title={labels.faq}>
          <dl className="grid gap-4">
            {report.faq.map((entry, index) => (
              <div key={index} className="report-item grid gap-1">
                <dt className="font-medium">{entry.question}</dt>
                <dd className="text-muted-foreground">
                  {entry.answer.text}
                  <Citations ids={entry.answer.sources} sources={sources} />
                </dd>
              </div>
            ))}
          </dl>
        </Section>
      )}

      {report.not_found.length > 0 && (
        <section className="report-section bg-muted/50 grid gap-2 rounded-xl border border-dashed p-4">
          <h2 className="flex items-center gap-2 font-semibold">
            <SearchXIcon className="size-4" aria-hidden="true" />
            {labels.not_found}
          </h2>
          <ul className="text-muted-foreground grid list-disc gap-1 pl-5 text-sm">
            {report.not_found.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      )}

      <Section title={labels.sources}>
        <ol className="grid gap-1 text-sm">
          {report.sources.map((source) => (
            <li key={source.id} className="flex gap-2">
              <span className="text-muted-foreground w-6 shrink-0">
                [{sourceNumber(source.id)}]
              </span>
              <a
                href={source.url}
                target="_blank"
                rel="noreferrer nofollow"
                className="hover:underline"
              >
                {source.title}
                <span className="text-muted-foreground block text-xs break-all">{source.url}</span>
              </a>
            </li>
          ))}
        </ol>
      </Section>

      <details className="text-muted-foreground text-sm print:hidden">
        <summary className="hover:text-foreground cursor-pointer">How this report was made</summary>
        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt>AI model</dt>
          <dd>
            {report.meta.provider} · {report.meta.model}
          </dd>
          <dt>Strategy</dt>
          <dd>{report.meta.strategy === "single_pass" ? "Single pass" : "Map-reduce"}</dd>
          <dt>Pages used</dt>
          <dd>{report.meta.pages_used}</dd>
          <dt>Citation coverage</dt>
          <dd>{Math.round(report.meta.citation_coverage * 100)}%</dd>
          <dt>Generated</dt>
          <dd>{new Date(report.meta.generated_at).toLocaleString()}</dd>
          <dt>Prompt version</dt>
          <dd>{report.meta.prompt_version}</dd>
        </dl>
        <p className="mt-2">
          AI can make mistakes. Every claim links to the page it came from; check important facts
          there.
        </p>
      </details>
    </article>
  );
}
