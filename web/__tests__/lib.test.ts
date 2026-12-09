import JSZip from "jszip";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, createJob, getJob } from "@/lib/api";
import { describeError, KNOWN_ERROR_CODES } from "@/lib/errors";
import { buildKbZip, kbFiles, renderPageFile } from "@/lib/kb-files";
import type { DeveloperKB, JobRequest } from "@/lib/types";
import { checkUrl } from "@/lib/url";

const REQUEST: JobRequest = {
  url: "https://shop.example/",
  max_pages: 5,
  max_depth: 1,
  language: "bn",
  length_tier: "auto",
  generate_report: true,
};

function mockFetch(response: Response) {
  const fetchMock = vi.fn().mockImplementation(async () => response.clone());
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("checkUrl", () => {
  it("adds https and accepts normal addresses", () => {
    expect(checkUrl("  example.com/about ")).toEqual({
      ok: true,
      url: "https://example.com/about",
    });
    expect(checkUrl("http://shop.example").ok).toBe(true);
  });

  it.each(["", "not a url", "ftp://x.com", "localhost", "https://user:pw@x.com"])(
    "rejects %j",
    (value) => expect(checkUrl(value).ok).toBe(false),
  );
});

describe("api client", () => {
  it("sends BYOK headers only with a report", async () => {
    const fetchMock = mockFetch(Response.json({ job_id: "j1" }, { status: 202 }));
    await createJob(REQUEST, { provider: "claude", key: "sk-test" });
    const headers = fetchMock.mock.calls[0][1].headers as Record<string, string>;
    expect(headers["X-LLM-Provider"]).toBe("claude");
    expect(headers["X-LLM-Key"]).toBe("sk-test");

    await createJob({ ...REQUEST, generate_report: false }, { provider: "claude", key: "sk" });
    expect(fetchMock.mock.calls[1][1].headers["X-LLM-Key"]).toBeUndefined();
  });

  it("maps error bodies and Retry-After to ApiError", async () => {
    mockFetch(
      Response.json(
        { error: { code: "rate_limited", message: "Daily limit" } },
        { status: 429, headers: { "Retry-After": "120" } },
      ),
    );
    const error = await getJob("x").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ code: "rate_limited", status: 429, retryAfterS: 120 });
  });

  it("turns network failures into network_error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(getJob("x")).rejects.toMatchObject({ code: "network_error", status: 0 });
  });
});

describe("error views", () => {
  it("has a designed state for every API code and a fallback", () => {
    for (const code of ["invalid_url", "blocked_url", "robots_disallowed", "server_busy"]) {
      expect(KNOWN_ERROR_CODES).toContain(code);
    }
    expect(describeError("rate_limited").action).toBe("byok");
    expect(describeError("something_new").title).toBe("Something went wrong");
  });
});

const KB = {
  site: {
    start_url: "https://shop.example/",
    host: "shop.example",
    title: "Shop",
    description: "",
  },
  generated_at: "2026-12-09T10:00:00Z",
  pages: [
    {
      page_id: "index",
      url: "https://shop.example/",
      final_url: "https://shop.example/",
      title: "Shop",
      description: "A shop",
      lang: null,
      canonical: null,
      published: null,
      modified: null,
      rank: 1,
      depth: 0,
      word_count: 3,
      extraction: "trafilatura",
      fetched_at: "2026-12-09T10:00:00.123456Z",
      markdown: "# Shop\n\nHello tea lovers.",
    },
  ],
  chunks: [],
  llms_txt: "# Shop\n",
  llms_full_txt: "# Shop\n",
  manifest: { pages: 1 },
  sitemap_tree: {},
} as unknown as DeveloperKB;

describe("knowledge base files", () => {
  it("mirrors the API's page front matter", () => {
    expect(renderPageFile(KB.pages[0])).toBe(
      '---\nurl: "https://shop.example/"\ntitle: "Shop"\ndescription: "A shop"\n' +
        'word_count: 3\nextraction: "trafilatura"\nfetched_at: "2026-12-09T10:00:00+00:00"\n' +
        "---\n\n# Shop\n\nHello tea lovers.\n",
    );
    expect(Object.keys(kbFiles(KB)).sort()).toEqual([
      "chunks.jsonl",
      "llms-full.txt",
      "llms.txt",
      "manifest.json",
      "pages/index.md",
      "sitemap-tree.json",
    ]);
  });

  it("builds a ZIP with every file under the host folder", async () => {
    const blob = await buildKbZip(KB);
    const zip = await JSZip.loadAsync(await blob.arrayBuffer());
    expect(await zip.file("shop.example/llms.txt")?.async("string")).toBe("# Shop\n");
    expect(zip.file("shop.example/pages/index.md")).not.toBeNull();
  });
});
