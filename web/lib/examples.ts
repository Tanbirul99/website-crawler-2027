/** Showcase results in public/examples/<slug>.json, made by api/scripts/generate_examples.py. */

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
  {
    slug: "plausible",
    title: "Plausible Analytics",
    url: "https://plausible.io/",
    kind: "SaaS",
    language: "English",
  },
  {
    slug: "simonwillison",
    title: "Simon Willison's Weblog",
    url: "https://simonwillison.net/",
    kind: "Blog",
    language: "English",
  },
];
