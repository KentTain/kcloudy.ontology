/**
 * 工作区映射与推荐 API（T18）
 * /ontology/api/v1/workspace/mappings：字段→本体属性映射 CRUD + suggest
 * 确定性推荐（不落盘）。targetProperty 为 canonical 引用；外部 URI（http(s)）
 * 与 om: 缩写原样透传，裸 id 由后端归一到 RESOURCE_BASE。
 */

import apiClient from "@/framework/api/client";
import { wsPath } from "./workspaceBase";

export type MappingStatus = "DRAFT" | "REVIEW" | "ACCEPTED" | "REJECTED";

export interface WorkspaceMapping {
  id: string;
  sourceField: string;
  targetProperty: string;
  targetPropertyId: string | null;
  sourceType: string | null;
  confidence: number | null;
  status: MappingStatus;
  version: number;
  updatedAt: string | null;
  createdBy?: string | null;
  createdAt?: string | null;
  reviewedBy?: string | null;
  reviewedAt?: string | null;
  reviewComment?: string | null;
}

export interface WorkspaceMappingPayload {
  sourceField: string;
  targetProperty: string;
  sourceType?: string | null;
  confidence?: number | null;
  status?: MappingStatus;
  expectedVersion?: number;
}

export interface WorkspaceMappingSuggestField {
  name: string;
  description?: string | null;
  dataType?: string | null;
  samples?: string[];
  glossaryTerms?: string[];
}

export interface MappingCandidate {
  uri: string;
  label: string;
  score: number;
  recommended: boolean;
  evidence: string[];
}

export interface MappingSuggestion {
  field: string;
  meaning: string;
  candidates: MappingCandidate[];
}

export interface MappingSuggestResult {
  suggestions: MappingSuggestion[];
  candidateSource: string;
  persisted: boolean;
}

export function listWorkspaceMappings(search?: string): Promise<WorkspaceMapping[]> {
  return apiClient.get(wsPath("/mappings"), {
    params: search ? { search } : undefined,
  });
}

export function suggestWorkspaceMappings(
  payload: WorkspaceMappingSuggestField[]
): Promise<MappingSuggestResult> {
  return apiClient.post(wsPath("/mappings/suggest"), { fields: payload });
}

export function createWorkspaceMapping(
  payload: WorkspaceMappingPayload
): Promise<WorkspaceMapping> {
  return apiClient.post(wsPath("/mappings"), payload);
}

export function getWorkspaceMapping(id: string): Promise<WorkspaceMapping> {
  return apiClient.get(wsPath(`/mappings/${id}`));
}

export function updateWorkspaceMapping(
  id: string,
  payload: WorkspaceMappingPayload
): Promise<WorkspaceMapping> {
  return apiClient.put(wsPath(`/mappings/${id}`), payload);
}

export function deleteWorkspaceMapping(id: string): Promise<{ deleted: string }> {
  return apiClient.delete(wsPath(`/mappings/${id}`));
}

// ---------- 映射治理（本体中心详情与映射治理增强 批 B）----------

export interface WorkspaceMappingRevision {
  id: string;
  mappingId: string;
  revisionNo: number;
  action: "create" | "update" | "review" | "delete";
  version: number;
  operatorId: string;
  comment: string | null;
  snapshot: Record<string, unknown>;
  createdAt: string | null;
}

export interface WorkspaceMappingDetail extends WorkspaceMapping {
  targetPropertyInfo: {
    uri: string;
    label: string | null;
    domain: string[];
    range: string[];
  } | null;
  sourceFieldCheck: {
    kind: "COLUMN" | "METRIC" | "UNKNOWN";
    fqn: string;
    column: string | null;
    sourceFieldMissing: boolean;
    hint: string | null;
    table?: { fqn: string; name: string; columnMissing?: boolean };
    metric?: { fqn: string; name: string };
  };
  revisions: WorkspaceMappingRevision[];
}

export function reviewWorkspaceMapping(
  id: string,
  payload: { decision: "ACCEPTED" | "REJECTED"; comment?: string | null; expectedVersion: number }
): Promise<WorkspaceMapping> {
  return apiClient.post(wsPath(`/mappings/${id}/review`), payload);
}

export function getWorkspaceMappingDetail(id: string): Promise<WorkspaceMappingDetail> {
  return apiClient.get(wsPath(`/mappings/${id}/detail`));
}

export function listWorkspaceMappingRevisions(
  id: string,
  limit = 50
): Promise<WorkspaceMappingRevision[]> {
  return apiClient.get(wsPath(`/mappings/${id}/revisions`), {
    params: { limit },
  });
}
