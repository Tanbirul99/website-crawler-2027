import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ReportView } from "@/components/report-view";
import { StageStepper } from "@/components/stage-stepper";
import { TooltipProvider } from "@/components/ui/tooltip";
import type { JobStatus, Report } from "@/lib/types";

const REPORT = {
  site_name: "Shop",
  site_type: "ecommerce",
  one_liner: "এটি একটি দোকান।",
  overview: [{ text: "Sells tea.", sources: ["S1"] }],
  offerings: [{ name: "Green tea", description: "Loose leaf.", sources: ["S2"] }],
  audience: [],
  how_it_works: [],
  pricing: [],
  contact_and_location: [],
  key_facts: [],
  trust_signals: [],
  faq: [{ question: "Shipping?", answer: { text: "Yes.", sources: ["S1"] } }],
  not_found: ["দাম বা প্ল্যানের তথ্য"],
  site_url: "https://shop.example/",
  language: "bn",
  length_tier: "brief",
  sources: [
    { id: "S1", page_id: "index", url: "https://shop.example/", title: "Home" },
    { id: "S2", page_id: "tea", url: "https://shop.example/tea", title: "Tea" },
  ],
  meta: {
    pages_used: 2,
    provider: "gemini",
    model: "gemini-3.5-flash-lite",
    strategy: "single_pass",
    citation_coverage: 1,
    reading_minutes: 1,
    generated_at: "2026-12-09T10:00:00Z",
    prompt_version: "2026-12-08.1",
  },
} as Report;

afterEach(cleanup);

describe("ReportView", () => {
  it("renders sections, Bangla labels and citation links", () => {
    render(
      <TooltipProvider>
        <ReportView report={REPORT} />
      </TooltipProvider>,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Shop" })).toBeTruthy();
    expect(screen.getByText("সংক্ষিপ্ত পরিচিতি")).toBeTruthy();
    expect(screen.getByText("ওয়েবসাইটে পাওয়া যায়নি")).toBeTruthy();
    const cite = screen.getByRole("link", { name: "Source 2: Tea" });
    expect(cite.getAttribute("href")).toBe("https://shop.example/tea");
    expect(screen.getByText("Online shop")).toBeTruthy();
  });
});

function status(state: JobStatus["state"], stages: string[]): JobStatus {
  return {
    id: "j",
    state,
    url: "https://shop.example/",
    created_at: "2026-12-09T10:00:00Z",
    expires_at: "2026-12-09T11:00:00Z",
    progress: { pages_done: 3, pages_total_estimate: 15, pages_queued: 2, current_url: null },
    timings: stages.map((stage) => ({ stage, duration_ms: 1200 })),
    warnings: [],
    result_ready: false,
  } as JobStatus;
}

describe("StageStepper", () => {
  it("marks the active stage while running", () => {
    render(<StageStepper status={status("building_kb", ["crawling"])} />);
    const current = screen.getByText("Building knowledge base").closest("li");
    expect(current?.getAttribute("aria-current")).toBe("step");
  });

  it("shows a skipped report stage when finished without one", () => {
    render(<StageStepper status={status("completed", ["crawling", "building_kb"])} />);
    expect(screen.getByText("skipped")).toBeTruthy();
  });
});
