/** Showcase results served from public/examples/<slug>.json (real ones generated in Phase 7). */

export type Example = { slug: string; title: string; url: string; kind: string; language: string };

export const EXAMPLES: Example[] = [
  {
    slug: "fastapi",
    title: "FastAPI",
    url: "https://fastapi.tiangolo.com/",
    kind: "Docs",
    language: "English",
  },
  {
    slug: "brac",
    title: "BRAC",
    url: "https://www.brac.net/",
    kind: "NGO",
    language: "বাংলা",
  },
];
