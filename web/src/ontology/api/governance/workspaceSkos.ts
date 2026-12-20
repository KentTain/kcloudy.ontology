/**
 * 工作区 SKOS 概念 API（T17）
 * /ontology/api/v1/workspace/{concept-schemes,concepts}：SKOS 体系/概念 CRUD +
 * 术语库导入（裸体契约）。scheme/broader/narrower 引用为资源 id；外部 URI（http(s)）
 * 与 om: 缩写原样透传。
 */

import apiClient from "@/framework/api/client";
import { wsPath } from "./workspaceBase";

export type SkosStatus = "DRAFT" | "PUBLISHED";

export interface WorkspaceConceptScheme {
  id: string;
  uri: string;
  prefLabel: string;
  status: SkosStatus;
  version: number;
  updatedAt: string | null;
  description: string | null;
  glossaryFqn: string | null;
}

export interface WorkspaceConcept {
  id: string;
  uri: string;
  prefLabel: string;
  status: SkosStatus;
  version: number;
  updatedAt: string | null;
  altLabel: string[];
  definition: string[];
  scheme: string | null;
  broader: string[];
  narrower: string[];
}

export interface WorkspaceConceptSchemePayload {
  prefLabel: string;
  description?: string | null;
  status?: SkosStatus;
  expectedVersion?: number;
}

export interface WorkspaceConceptPayload {
  prefLabel: string;
  altLabel?: string[];
  definition?: string[];
  scheme?: string | null;
  broader?: string[];
  narrower?: string[];
  status?: SkosStatus;
  expectedVersion?: number;
}

export interface GlossaryTermImportPayload {
  fqn?: string | null;
  fullyQualifiedName?: string | null;
  name?: string | null;
  displayName?: string | null;
  parentFqn?: string | null;
  parent?: string | null;
  description?: string | null;
  synonyms?: string[];
}

export interface GlossaryImportPayload {
  glossary?: { displayName?: string | null; name?: string | null } | null;
  glossaryFqn?: string | null;
  glossaryName?: string | null;
  terms: GlossaryTermImportPayload[];
}

export interface GlossaryImportResult {
  schemeId: string;
  glossary: string;
  imported: number;
}

export function listWorkspaceConceptSchemes(search?: string): Promise<WorkspaceConceptScheme[]> {
  return apiClient.get(wsPath("/concept-schemes"), {
    params: search ? { search } : undefined,
  });
}

export function createWorkspaceConceptScheme(
  payload: WorkspaceConceptSchemePayload
): Promise<WorkspaceConceptScheme> {
  return apiClient.post(wsPath("/concept-schemes"), payload);
}

export function getWorkspaceConceptScheme(id: string): Promise<WorkspaceConceptScheme> {
  return apiClient.get(wsPath(`/concept-schemes/${id}`));
}

export function updateWorkspaceConceptScheme(
  id: string,
  payload: WorkspaceConceptSchemePayload
): Promise<WorkspaceConceptScheme> {
  return apiClient.put(wsPath(`/concept-schemes/${id}`), payload);
}

export function deleteWorkspaceConceptScheme(id: string): Promise<{ deleted: string }> {
  return apiClient.delete(wsPath(`/concept-schemes/${id}`));
}

export function listWorkspaceConcepts(search?: string): Promise<WorkspaceConcept[]> {
  return apiClient.get(wsPath("/concepts"), {
    params: search ? { search } : undefined,
  });
}

export function importWorkspaceConceptsFromGlossary(
  payload: GlossaryImportPayload
): Promise<GlossaryImportResult> {
  return apiClient.post(wsPath("/concepts/import-from-glossary"), payload);
}

export function createWorkspaceConcept(
  payload: WorkspaceConceptPayload
): Promise<WorkspaceConcept> {
  return apiClient.post(wsPath("/concepts"), payload);
}

export function getWorkspaceConcept(id: string): Promise<WorkspaceConcept> {
  return apiClient.get(wsPath(`/concepts/${id}`));
}

export function updateWorkspaceConcept(
  id: string,
  payload: WorkspaceConceptPayload
): Promise<WorkspaceConcept> {
  return apiClient.put(wsPath(`/concepts/${id}`), payload);
}

export function deleteWorkspaceConcept(id: string): Promise<{ deleted: string }> {
  return apiClient.delete(wsPath(`/concepts/${id}`));
}
