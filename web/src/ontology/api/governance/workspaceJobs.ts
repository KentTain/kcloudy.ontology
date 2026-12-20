/**
 * 本体异步任务 API（双中心批 E，对齐后端 jobs 八端点）
 */
import apiClient from "@/framework/api/client";

import { wsPath } from "./workspaceBase";

export interface OntologyJob {
  id: string;
  jobId: string;
  jobType: "INFERENCE" | "INDIVIDUAL_GENERATION" | "SHACL_VALIDATION" | "RELEASE_PUBLISH";
  applicationId: string;
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELLED";
  params: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error: string | null;
  processed: number;
  total: number | null;
  parentJobId: string | null;
  submittedAt: string | null;
  startedAt: string | null;
  finishedAt: string | null;
}

export interface InferenceJobPayload {
  inferenceLevel: "NONE" | "RDFS" | "OWL_LITE" | "OWL_DL";
  reasonerProvider?: "JENA" | "HERMIT" | null;
  content?: string | null;
  format?: string | null;
  materialize: boolean;
  maxMaterializedTriples: number;
}

export function listJobs(params?: {
  type?: string;
  status?: string;
  limit?: number;
}): Promise<OntologyJob[]> {
  return apiClient.get(wsPath("/jobs"), { params });
}

export function getJob(jobId: string): Promise<OntologyJob> {
  return apiClient.get(`${wsPath("/jobs")}/${encodeURIComponent(jobId)}`);
}

export function submitInferenceJob(payload: InferenceJobPayload): Promise<OntologyJob> {
  return apiClient.post(`${wsPath("/jobs")}/inference`, payload);
}

export function submitIndividualGenerationJob(payload: {
  class: string;
  rows: Record<string, unknown>[];
  businessKeyField?: string | null;
  sourceSystem?: string | null;
  mappings?: { sourceField: string; targetProperty: string }[];
}): Promise<OntologyJob> {
  return apiClient.post(`${wsPath("/jobs")}/individual-generation`, payload);
}

export function submitShaclValidationJob(payload: {
  scope?: string;
  content?: string | null;
  shapeContent?: string | null;
}): Promise<OntologyJob> {
  return apiClient.post(`${wsPath("/jobs")}/shacl-validation`, payload);
}

export function submitReleasePublishJob(payload: { releaseId: string }): Promise<OntologyJob> {
  return apiClient.post(`${wsPath("/jobs")}/release-publish`, payload);
}

export function cancelJob(jobId: string): Promise<OntologyJob> {
  return apiClient.post(`${wsPath("/jobs")}/${encodeURIComponent(jobId)}/cancel`);
}

export function retryJob(jobId: string): Promise<OntologyJob> {
  return apiClient.post(`${wsPath("/jobs")}/${encodeURIComponent(jobId)}/retry`);
}
