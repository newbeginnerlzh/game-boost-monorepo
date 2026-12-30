import { apiRequest } from "./client";
import type { components } from "./schema";

export type HealthResponse = components["schemas"]["HealthResponse"];
export type ReadyResponse = components["schemas"]["ReadyResponse"];
export type ContractsSnapshotOut = components["schemas"]["ContractsSnapshotOut"];

export function fetchHealthz(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/healthz");
}

export function fetchReadyz(): Promise<ReadyResponse> {
  return apiRequest<ReadyResponse>("/readyz");
}

export function fetchContractsSnapshot(): Promise<ContractsSnapshotOut> {
  return apiRequest<ContractsSnapshotOut>("/api/v1/meta/contracts");
}
