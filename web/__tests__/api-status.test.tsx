import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiStatus } from "@/components/api-status";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("ApiStatus", () => {
  it("shows the API version when the health check succeeds", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ status: "ok", version: "0.1.0" })),
    );

    render(<ApiStatus />);

    expect(await screen.findByText("API online · v0.1.0")).toBeDefined();
  });

  it("retries while the server wakes up, then reports online", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValue(jsonResponse({ status: "ok", version: "0.1.0" }));
    vi.stubGlobal("fetch", fetchMock);

    render(<ApiStatus retryDelayMs={0} maxAttempts={3} />);

    expect(await screen.findByText("API online · v0.1.0")).toBeDefined();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("reports offline after the last attempt fails", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({}, 503));
    vi.stubGlobal("fetch", fetchMock);

    render(<ApiStatus retryDelayMs={0} maxAttempts={2} />);

    expect(await screen.findByText(/API offline/)).toBeDefined();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
