/**
 * The only place that talks to the API. Every request goes through here.
 */

import type {
  JobCreated,
  JobRequest,
  JobResult,
  JobStatus,
  LimitsResponse,
  LlmProvider,
} from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(
  /\/+$/,
  "",
);

export type Health = {
  status: "ok";
  version: string;
};

export type ByokCredentials = { provider: LlmProvider; key: string };

/** An API error with the public code from `{"error": {code, message}}`. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
    readonly retryAfterS?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const HEALTH_TIMEOUT_MS = 10_000;
const REQUEST_TIMEOUT_MS = 20_000;

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      cache: "no-store",
      ...init,
      signal: init.signal ?? AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(
      "network_error",
      "Could not reach the server. It may be waking up; please try again in a moment.",
      0,
    );
  }
  if (response.ok) return (await response.json()) as T;

  let code = `http_${response.status}`;
  let message = `The server answered with status ${response.status}.`;
  try {
    const body = (await response.json()) as { error?: { code?: string; message?: string } };
    if (body.error?.code) code = body.error.code;
    if (body.error?.message) message = body.error.message;
  } catch {
    // Not JSON: keep the generic message.
  }
  const retryAfter = Number(response.headers.get("Retry-After"));
  throw new ApiError(
    code,
    message,
    response.status,
    Number.isFinite(retryAfter) && retryAfter > 0 ? retryAfter : undefined,
  );
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const timeout = AbortSignal.timeout(HEALTH_TIMEOUT_MS);
  return request<Health>("/health", {
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  });
}

export function createJob(body: JobRequest, byok?: ByokCredentials | null): Promise<JobCreated> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (byok?.key && body.generate_report) {
    headers["X-LLM-Provider"] = byok.provider;
    headers["X-LLM-Key"] = byok.key;
  }
  return request<JobCreated>("/api/jobs", {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
}

export function getJob(id: string): Promise<JobStatus> {
  return request<JobStatus>(`/api/jobs/${encodeURIComponent(id)}`);
}

export function getResult(id: string): Promise<JobResult> {
  return request<JobResult>(`/api/jobs/${encodeURIComponent(id)}/result`);
}

export function getLimits(): Promise<LimitsResponse> {
  return request<LimitsResponse>("/api/limits");
}
