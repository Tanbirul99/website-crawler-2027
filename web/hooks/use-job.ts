"use client";

import { useMutation, useQuery } from "@tanstack/react-query";

import { ApiError, type ByokCredentials, createJob, getJob, getResult } from "@/lib/api";
import { FINISHED_STATES, type JobRequest } from "@/lib/types";

const POLL_MS = 1_500;

export function useCreateJob() {
  return useMutation({
    mutationFn: ({ body, byok }: { body: JobRequest; byok?: ByokCredentials | null }) =>
      createJob(body, byok),
  });
}

function retryUnlessFinal(failures: number, error: Error): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
  return failures < 3;
}

export function useJob(id: string) {
  return useQuery({
    queryKey: ["job", id],
    queryFn: () => getJob(id),
    // Stop polling once the job is finished or the API gave a final error (e.g. job expired).
    refetchInterval: (query) => {
      if (query.state.status === "error") return false;
      const data = query.state.data;
      return data && FINISHED_STATES.has(data.state) ? false : POLL_MS;
    },
    retry: retryUnlessFinal,
  });
}

export function useResult(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ["result", id],
    queryFn: () => getResult(id),
    enabled,
    staleTime: Infinity,
    retry: retryUnlessFinal,
  });
}
