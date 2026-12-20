/**
 * 工作区 TBox 建模 API（T14）
 * /ontology/api/v1/workspace/{classes,properties}：OWL 类/属性 CRUD（裸体契约）。
 * 父类/域/范围引用为资源 id；外部 URI（http(s)）与 om: 缩写原样透传。
 */

import apiClient from "@/framework/api/client";
import { wsPath } from "./workspaceBase";

export interface GlossaryTermSnapshot {
  id: string;
  fqn: string | null;
  name: string | null;
  version: number | null;
}

export interface WorkspaceClass {
  id: string;
  uri: string;
  name: string;
  label: string;
  comment: string | null;
  version: number;
  parentClass: string[];
  glossaryTerms?: GlossaryTermSnapshot[];
}

export interface WorkspaceProperty {
  id: string;
  uri: string;
  name: string;
  label: string;
  comment: string | null;
  version: number;
  propertyType: "DATATYPE" | "OBJECT";
  domain: string[];
  range: string[];
  glossaryTerms?: GlossaryTermSnapshot[];
}

export interface WorkspaceClassPayload {
  name: string;
  label: string;
  comment?: string | null;
  parentClass?: string[];
  glossaryTerms?: { id: string }[] | null;
  expectedVersion?: number;
}

export interface WorkspacePropertyPayload {
  name: string;
  label: string;
  comment?: string | null;
  propertyType: "DATATYPE" | "OBJECT";
  domain?: string[];
  range?: string[];
  glossaryTerms?: { id: string }[] | null;
  expectedVersion?: number;
}

export function listWorkspaceClasses(search?: string): Promise<WorkspaceClass[]> {
  return apiClient.get(wsPath("/classes"), {
    params: search ? { search } : undefined,
  });
}

export function createWorkspaceClass(payload: WorkspaceClassPayload): Promise<WorkspaceClass> {
  return apiClient.post(wsPath("/classes"), payload);
}

export function updateWorkspaceClass(
  id: string,
  payload: WorkspaceClassPayload
): Promise<WorkspaceClass> {
  return apiClient.put(wsPath(`/classes/${id}`), payload);
}

export function deleteWorkspaceClass(id: string): Promise<{ deleted: string }> {
  return apiClient.delete(wsPath(`/classes/${id}`));
}

export function listWorkspaceProperties(search?: string): Promise<WorkspaceProperty[]> {
  return apiClient.get(wsPath("/properties"), {
    params: search ? { search } : undefined,
  });
}

export function createWorkspaceProperty(
  payload: WorkspacePropertyPayload
): Promise<WorkspaceProperty> {
  return apiClient.post(wsPath("/properties"), payload);
}

export function updateWorkspaceProperty(
  id: string,
  payload: WorkspacePropertyPayload
): Promise<WorkspaceProperty> {
  return apiClient.put(wsPath(`/properties/${id}`), payload);
}

export function deleteWorkspaceProperty(id: string): Promise<{ deleted: string }> {
  return apiClient.delete(wsPath(`/properties/${id}`));
}
