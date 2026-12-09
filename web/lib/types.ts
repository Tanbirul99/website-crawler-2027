import type { components } from "./api-types";

type Schemas = components["schemas"];

export type JobRequest = Schemas["JobRequest"];
export type JobCreated = Schemas["JobCreated"];
export type JobStatus = Schemas["JobStatus"];
export type JobState = JobStatus["state"];
export type JobResult = Schemas["JobResult"];
export type Report = Schemas["Report"];
export type ReportSource = Schemas["ReportSource"];
export type Claim = Schemas["Claim"];
export type Item = Schemas["Item"];
export type FaqEntry = Schemas["FaqEntry"];
export type DeveloperKB = Schemas["DeveloperKB"];
export type ExtractedPage = Schemas["ExtractedPage"];
export type Chunk = Schemas["Chunk"];
export type LimitsResponse = Schemas["LimitsResponse"];

export type Language = JobRequest["language"];
export type LengthChoice = JobRequest["length_tier"];
export type LlmProvider = "gemini" | "groq" | "claude";

export const FINISHED_STATES: ReadonlySet<JobState> = new Set([
  "completed",
  "completed_partial",
  "failed",
]);
