/** A designed UI state for every public error code (ARCHITECTURE §5, ADR-016). */

export type ErrorAction = "retry" | "edit" | "byok" | "new" | "wait";

export type ErrorView = { title: string; hint: string; action: ErrorAction };

const VIEWS: Record<string, ErrorView> = {
  invalid_url: {
    title: "That address does not look right",
    hint: "Check the spelling, e.g. example.com or https://example.com/about.",
    action: "edit",
  },
  blocked_url: {
    title: "This address cannot be crawled",
    hint: "For safety, private, local and internal addresses are blocked. Try a public website.",
    action: "edit",
  },
  unresolvable_host: {
    title: "We could not find that website",
    hint: "The domain does not resolve. Check the spelling or try again later.",
    action: "edit",
  },
  robots_disallowed: {
    title: "The website asks crawlers not to visit",
    hint: "Its robots.txt forbids crawling, and we respect that. Try another website.",
    action: "edit",
  },
  fetch_error: {
    title: "The website did not respond",
    hint: "It may be down, slow or blocking automated visits. Try again later.",
    action: "retry",
  },
  no_pages: {
    title: "No readable pages found",
    hint: "The site may be empty, need a login, or be built entirely in JavaScript.",
    action: "edit",
  },
  job_timeout: {
    title: "This website took too long",
    hint: "Try fewer pages or a smaller link depth in the advanced options.",
    action: "edit",
  },
  rate_limited: {
    title: "Daily limit reached",
    hint: "You have used today's free jobs from this network. Add your own LLM key for more, or come back tomorrow.",
    action: "byok",
  },
  server_busy: {
    title: "The server is busy",
    hint: "It is processing other websites right now. Please try again in a minute.",
    action: "wait",
  },
  job_not_found: {
    title: "Job not found",
    hint: "The link may be wrong, or the server restarted. Start a new job.",
    action: "new",
  },
  job_expired: {
    title: "This job has expired",
    hint: "Results are kept for 60 minutes. Start a new job to see them again.",
    action: "new",
  },
  server_restart: {
    title: "The server restarted",
    hint: "Free hosting restarts now and then. Please start the job again.",
    action: "retry",
  },
  job_failed: {
    title: "This job produced no result",
    hint: "Start a new job, or try another website.",
    action: "new",
  },
  invalid_request: {
    title: "Something in the request was not accepted",
    hint: "Check the options and try again.",
    action: "edit",
  },
  network_error: {
    title: "Cannot reach the server",
    hint: "Free hosting sleeps when idle and can take up to a minute to wake up.",
    action: "retry",
  },
  internal_error: {
    title: "Something went wrong on our side",
    hint: "Please try again. If it keeps happening, try another website.",
    action: "retry",
  },
};

const FALLBACK: ErrorView = {
  title: "Something went wrong",
  hint: "Please try again.",
  action: "retry",
};

export function describeError(code: string): ErrorView {
  return VIEWS[code] ?? FALLBACK;
}

export const KNOWN_ERROR_CODES = Object.keys(VIEWS);
