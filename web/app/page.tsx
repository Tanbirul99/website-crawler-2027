import { BookOpenTextIcon, FileTextIcon, GlobeIcon, SparklesIcon } from "lucide-react";
import Link from "next/link";

import { ApiStatus } from "@/components/api-status";
import { JobForm } from "@/components/job-form";
import { Badge } from "@/components/ui/badge";
import { EXAMPLES } from "@/lib/examples";

const STEPS = [
  {
    icon: GlobeIcon,
    title: "Crawl politely",
    text: "Reads robots.txt and the sitemap, then visits the most important pages first, slowly.",
  },
  {
    icon: FileTextIcon,
    title: "Extract the content",
    text: "Strips menus, ads and footers, and keeps clean Markdown for every page.",
  },
  {
    icon: BookOpenTextIcon,
    title: "Build the knowledge base",
    text: "llms.txt, RAG-ready chunks, metadata and a site tree, downloadable as one ZIP.",
  },
  {
    icon: SparklesIcon,
    title: "Explain it simply",
    text: "An AI writes a short report in English or Bangla, citing the page behind every claim.",
  },
];

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-5xl flex-col gap-16 px-4 py-12 sm:py-16">
      <section className="mx-auto flex w-full max-w-2xl flex-col gap-6">
        <ApiStatus />
        <div className="grid gap-3">
          <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
            Understand any website in a minute.
          </h1>
          <p className="text-muted-foreground text-lg text-pretty">
            Enter an address. Get a developer-ready knowledge base and a plain-language report that
            anyone can read, with every claim linked to its source.
          </p>
        </div>
        <JobForm />
      </section>

      <section aria-labelledby="how-heading" className="grid gap-6">
        <h2 id="how-heading" className="text-2xl font-semibold tracking-tight">
          How it works
        </h2>
        <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step, index) => (
            <li key={step.title} className="bg-card grid gap-2 rounded-xl border p-4">
              <step.icon className="text-primary size-5" aria-hidden="true" />
              <h3 className="font-medium">
                {index + 1}. {step.title}
              </h3>
              <p className="text-muted-foreground text-sm">{step.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="examples" aria-labelledby="examples-heading" className="grid gap-6">
        <div className="grid gap-1">
          <h2 id="examples-heading" className="text-2xl font-semibold tracking-tight">
            Examples
          </h2>
          <p className="text-muted-foreground text-sm">
            Ready-made results. They work even when the server is asleep.
          </p>
        </div>
        <ul className="grid gap-4 sm:grid-cols-2">
          {EXAMPLES.map((example) => (
            <li key={example.slug}>
              <Link
                href={`/examples/${example.slug}`}
                className="bg-card hover:border-primary/50 grid gap-2 rounded-xl border p-4 transition-colors"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{example.title}</span>
                  <span className="flex gap-1">
                    <Badge variant="secondary">{example.kind}</Badge>
                    <Badge variant="outline">{example.language}</Badge>
                  </span>
                </div>
                <span className="text-muted-foreground truncate text-sm">{example.url}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
