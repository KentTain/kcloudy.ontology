/**
 * 本体应用 API（双中心改造批 A，对齐后端 /ontology/applications 域）
 */
import apiClient from "@/framework/api/client";

import type { OntologyApplicationConfig } from "./workspaceBase";

export interface OntologyApplication {
  id: string;
  name: string;
  displayName: string | null;
  description: string | null;
  config: OntologyApplicationConfig;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface OntologyApplicationListResponse {
  data: OntologyApplication[];
  paging: { total: number; limit: number; offset: number };
}

export interface OntologyApplicationPayload {
  name: string;
  displayName?: string | null;
  description?: string | null;
  config?: Partial<OntologyApplicationConfig>;
}

const BASE = "/ontology/api/v1/ontology/applications";

export function listOntologyApplications(params?: {
  search?: string;
  limit?: number;
  offset?: number;
}): Promise<OntologyApplicationListResponse> {
  return apiClient.get(BASE, { params });
}

export function getOntologyApplication(name: string): Promise<OntologyApplication> {
  return apiClient.get(`${BASE}/${encodeURIComponent(name)}`);
}

export function createOntologyApplication(
  payload: OntologyApplicationPayload
): Promise<OntologyApplication> {
  return apiClient.post(BASE, payload);
}

export function updateOntologyApplication(
  name: string,
  payload: { displayName?: string | null; description?: string | null }
): Promise<OntologyApplication> {
  return apiClient.put(`${BASE}/${encodeURIComponent(name)}`, payload);
}

export function updateOntologyApplicationConfig(
  name: string,
  config: OntologyApplicationConfig
): Promise<OntologyApplication> {
  return apiClient.put(`${BASE}/${encodeURIComponent(name)}/config`, { config });
}

export function deleteOntologyApplication(name: string): Promise<{ deleted: string }> {
  return apiClient.delete(`${BASE}/${encodeURIComponent(name)}`);
}

export interface ApplicationGraphResponse {
  application: string;
  scope: string;
  mode: string;
  graph: {
    nodes: {
      id: string;
      uri: string;
      kind: string;
      name: string;
      label: string;
      source?: "workspace" | "shared";
    }[];
    edges: { source: string; target: string; relation: string }[];
    stats: Record<string, number>;
  };
  unresolvedReferences: { uri: string; status: "outsideAvailableVocabulary" | "notChecked" }[];
  omittedReferences: string[];
  truncated: boolean;
  sourceTruncated: boolean;
  countsExact: boolean;
}

export function getApplicationGraph(
  name: string,
  params?: { scope?: string; mode?: string; limit?: number }
): Promise<ApplicationGraphResponse> {
  return apiClient.get(`${BASE}/${encodeURIComponent(name)}/graph`, { params });
}
