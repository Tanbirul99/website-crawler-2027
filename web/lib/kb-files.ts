/** The KB as files, mirroring `kb_files()` in api/app/extract/kb.py, and the ZIP builder. */

import JSZip from "jszip";

import type { DeveloperKB, ExtractedPage } from "./types";

export function renderPageFile(page: ExtractedPage): string {
  const front: Record<string, unknown> = {
    url: page.final_url,
    title: page.title,
    description: page.description,
    lang: page.lang,
    canonical: page.canonical,
    published: page.published,
    modified: page.modified,
    word_count: page.word_count,
    extraction: page.extraction,
    fetched_at: page.fetched_at.replace(/\.\d+/, "").replace(/Z$/, "+00:00"),
  };
  const lines = ["---"];
  for (const [key, value] of Object.entries(front)) {
    if (value === null || value === undefined) continue;
    lines.push(`${key}: ${JSON.stringify(value)}`);
  }
  lines.push("---", "", page.markdown, "");
  return lines.join("\n");
}

export function kbFiles(kb: DeveloperKB): Record<string, string> {
  const files: Record<string, string> = {
    "llms.txt": kb.llms_txt,
    "llms-full.txt": kb.llms_full_txt,
    "chunks.jsonl": kb.chunks.map((chunk) => JSON.stringify(chunk) + "\n").join(""),
    "manifest.json": JSON.stringify(kb.manifest, null, 2) + "\n",
    "sitemap-tree.json": JSON.stringify(kb.sitemap_tree, null, 2) + "\n",
  };
  for (const page of kb.pages) files[`pages/${page.page_id}.md`] = renderPageFile(page);
  return files;
}

export async function buildKbZip(kb: DeveloperKB): Promise<Blob> {
  const zip = new JSZip();
  const folder = zip.folder(kb.site.host) ?? zip;
  for (const [path, content] of Object.entries(kbFiles(kb))) folder.file(path, content);
  return zip.generateAsync({ type: "blob", compression: "DEFLATE" });
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1_000);
}
