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
    refetchInterval: (query) =>
      query.state.data && FINISHED_STATES.has(query.state.data.state) ? false : POLL_MS,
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
