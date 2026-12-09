"use client";

import { DownloadIcon, FileIcon, FileJsonIcon, FolderIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { CopyButton } from "@/components/copy-button";
import { Markdown } from "@/components/markdown";
import { Button } from "@/components/ui/button";
import { buildKbZip, downloadBlob, kbFiles } from "@/lib/kb-files";
import { cn } from "@/lib/utils";
import type { Chunk, DeveloperKB } from "@/lib/types";

const CHUNK_PAGE = 30;

function ChunkInspector({ chunks }: { chunks: Chunk[] }) {
  const [shown, setShown] = useState(CHUNK_PAGE);
  return (
    <div className="grid gap-3">
      <p className="text-muted-foreground text-sm">
        {chunks.length} chunks, about{" "}
        {chunks.reduce((sum, c) => sum + c.tokens, 0).toLocaleString()} tokens. Each line of
        chunks.jsonl is one of these.
      </p>
      {chunks.slice(0, shown).map((chunk) => (
        <div key={chunk.chunk_id} className="grid gap-1 rounded-lg border p-3 text-sm">
          <div className="text-muted-foreground flex flex-wrap justify-between gap-2 text-xs">
            <span className="font-mono">{chunk.chunk_id}</span>
            <span>{chunk.tokens} tokens</span>
          </div>
          <p className="font-medium">{chunk.heading_path.join(" › ") || chunk.title}</p>
          <p className="text-muted-foreground line-clamp-3 whitespace-pre-line">{chunk.text}</p>
        </div>
      ))}
      {shown < chunks.length && (
        <Button variant="outline" size="sm" onClick={() => setShown((n) => n + CHUNK_PAGE)}>
          Show more chunks
        </Button>
      )}
    </div>
  );
}

export function KbView({ kb }: { kb: DeveloperKB }) {
  const files = useMemo(() => kbFiles(kb), [kb]);
  const paths = Object.keys(files);
  const rootFiles = paths.filter((path) => !path.includes("/"));
  const pageFiles = paths.filter((path) => path.startsWith("pages/"));
  const [selected, setSelected] = useState("llms.txt");
  const [raw, setRaw] = useState(false);
  const [zipping, setZipping] = useState(false);

  const content = files[selected] ?? "";
  const page = selected.startsWith("pages/")
    ? kb.pages.find((p) => `pages/${p.page_id}.md` === selected)
    : undefined;
  const words = kb.pages.reduce((sum, p) => sum + p.word_count, 0);

  async function downloadZip() {
    setZipping(true);
    try {
      downloadBlob(await buildKbZip(kb), `${kb.site.host}-knowledge-base.zip`);
    } finally {
      setZipping(false);
    }
  }

  function fileButton(path: string, label = path) {
    const Icon = path.endsWith(".json") || path.endsWith(".jsonl") ? FileJsonIcon : FileIcon;
    return (
      <li key={path}>
        <button
          type="button"
          onClick={() => {
            setSelected(path);
            setRaw(false);
          }}
          aria-current={selected === path ? "true" : undefined}
          className={cn(
            "hover:bg-muted flex w-full items-center gap-2 rounded-md px-2 py-1 text-left",
            selected === path && "bg-muted font-medium",
          )}
        >
          <Icon className="text-muted-foreground size-3.5 shrink-0" aria-hidden="true" />
          <span className="truncate">{label}</span>
        </button>
      </li>
    );
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-muted-foreground mr-auto text-sm">
          {kb.pages.length} pages · {words.toLocaleString()} words · {kb.chunks.length} chunks
        </p>
        <Button size="sm" onClick={downloadZip} disabled={zipping}>
          <DownloadIcon />
          {zipping ? "Preparing…" : "Download ZIP"}
        </Button>
        <Button
          size="sm"
          variant="outline"
          onClick={() =>
            downloadBlob(
              new Blob([JSON.stringify(kb, null, 2)], { type: "application/json" }),
              `${kb.site.host}-knowledge-base.json`,
            )
          }
        >
          <FileJsonIcon />
          Download JSON
        </Button>
      </div>

      <div className="grid gap-4 md:grid-cols-[15rem_1fr]">
        <nav aria-label="Knowledge base files" className="rounded-xl border p-2 text-sm">
          <ul className="grid gap-0.5">
            {rootFiles.map((path) => fileButton(path))}
            <li className="text-muted-foreground mt-2 flex items-center gap-2 px-2 py-1">
              <FolderIcon className="size-3.5" aria-hidden="true" /> pages/
            </li>
            <li>
              <ul className="grid max-h-80 gap-0.5 overflow-y-auto pl-3 md:max-h-[28rem]">
                {pageFiles.map((path) => fileButton(path, path.slice("pages/".length)))}
              </ul>
            </li>
          </ul>
        </nav>

        <section
          aria-label={selected}
          className="grid min-w-0 content-start gap-3 rounded-xl border p-4"
        >
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="mr-auto font-mono text-sm">{selected}</h3>
            {page && (
              <Button size="sm" variant="ghost" onClick={() => setRaw((value) => !value)}>
                {raw ? "Rendered" : "Raw Markdown"}
              </Button>
            )}
            <CopyButton text={content} />
          </div>
          {page && !raw ? (
            <>
              <a
                href={page.final_url}
                target="_blank"
                rel="noreferrer nofollow"
                className="text-muted-foreground text-xs break-all underline underline-offset-4"
              >
                {page.final_url}
              </a>
              <Markdown>{page.markdown}</Markdown>
            </>
          ) : selected === "chunks.jsonl" ? (
            <ChunkInspector chunks={kb.chunks} />
          ) : (
            <pre className="bg-muted/50 max-h-[32rem] overflow-auto rounded-lg p-3 font-mono text-xs whitespace-pre-wrap">
              {content}
            </pre>
          )}
        </section>
      </div>
    </div>
  );
}
