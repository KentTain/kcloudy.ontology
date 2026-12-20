/**
 * 能力问题（CQ）API（双中心批 G + 差异补齐批 E：双模式结构化/legacy）
 */
import apiClient from "@/framework/api/client";

import { wsPath } from "./workspaceBase";

const base = (application: string) => wsPath("/competency-questions", application);

export type CompetencyKind = "list" | "filter" | "relationship";
export type CompetencyAssertion = "nonempty" | "empty" | "count" | "exact";
export type CompetencyRunStatus = "passed" | "failed" | "blocked" | "error" | "completed";

export interface CompetencyQuestion {
  id: string;
  name: string;
  description: string | null;
  mode?: "STRUCTURED" | "SPARQL";
  kind?: CompetencyKind | null;
  classUri?: string | null;
  propertyUri?: string | null;
  operator?: string | null;
  value?: string | null;
  assertion?: CompetencyAssertion | null;
  expectedCount?: number | null;
  expected?: string[] | Record<string, unknown> | null;
  purpose?: string | null;
  required?: boolean;
  sparql?: string | null;
  appId: string;
  version: number;
  updatedAt: string;
  latestRun?: {
    at: string;
    mode?: string;
    status?: CompetencyRunStatus | null;
    passed?: boolean | null;
    rowCount: number;
    fingerprint?: string | null;
    questionVersion?: number | null;
    error?: string | null;
  } | null;
}

export interface CompetencyQuestionPayload {
  name: string;
  description?: string | null;
  expectedVersion?: number;
  kind: CompetencyKind;
  classUri: string;
  propertyUri?: string | null;
  operator?: string | null;
  value?: string | null;
  assertion?: CompetencyAssertion;
  expectedCount?: number | null;
  expected?: string[] | null;
  purpose?: string | null;
  required?: boolean;
}

export interface CompetencyResultRow {
  uri: string;
  label: string | null;
  businessKey: string | null;
  value?: string;
}

export interface CompetencyRun {
  id: string;
  questionId: string;
  at: string;
  graph: string;
  mode?: "STRUCTURED" | "SPARQL";
  status?: CompetencyRunStatus | null;
  passed?: boolean | null;
  fingerprint?: string | null;
  questionVersion?: number | null;
  explanation?: string | null;
  actual: Record<string, string>[] | string[];
  results?: CompetencyResultRow[];
  evidence?: CompetencyResultRow[];
  evidenceLimited?: boolean;
  missing?: string[];
  unexpected?: string[];
  rowCount?: number;
  error?: string | null;
  latestRun?: { at: string; rowCount: number; error?: string | null };
}

export interface CompetencyContextItem {
  uri: string;
  id: string;
  name: string;
  label: string;
  propertyType?: string;
}

export interface CompetencyContext {
  graph: string;
  fingerprint: string;
  counts: Record<string, number>;
  maxResults: number;
  classes: CompetencyContextItem[];
  properties: CompetencyContextItem[];
  individuals: CompetencyContextItem[];
}

export function listCompetencyQuestions(application: string): Promise<CompetencyQuestion[]> {
  return apiClient.get(base(application));
}

export function createCompetencyQuestion(
  application: string,
  payload: CompetencyQuestionPayload
): Promise<CompetencyQuestion> {
  return apiClient.post(base(application), payload);
}

export function updateCompetencyQuestion(
  application: string,
  id: string,
  payload: CompetencyQuestionPayload & { expectedVersion: number }
): Promise<CompetencyQuestion> {
  return apiClient.put(`${base(application)}/${encodeURIComponent(id)}`, payload);
}

export function deleteCompetencyQuestion(
  application: string,
  id: string
): Promise<{ deleted: string }> {
  return apiClient.delete(`${base(application)}/${encodeURIComponent(id)}`);
}

export function runCompetencyQuestion(application: string, id: string): Promise<CompetencyRun> {
  return apiClient.post(`${base(application)}/${encodeURIComponent(id)}/runs`);
}

export function competencyRunHistory(application: string, id: string): Promise<CompetencyRun[]> {
  return apiClient.get(`${base(application)}/${encodeURIComponent(id)}/runs/history`);
}

export function competencyContext(application: string): Promise<CompetencyContext> {
  return apiClient.get(wsPath("/competency-context", application));
}
