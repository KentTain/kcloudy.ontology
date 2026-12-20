/**
 * 工作区实例（ABox）API（双中心批 C1/C5，对齐后端 individuals 六端点 + generate）
 */
import apiClient from "@/framework/api/client";

import { metadataRequest } from "@/ontology/api/om/metadata-client";
import { wsPath } from "./workspaceBase";

export interface OntologyIndividual {
  id: string;
  uri: string;
  name: string;
  class: string;
  businessKey: string | null;
  sourceSystem: string | null;
  version: number;
  properties: Record<string, unknown>;
}

export interface IndividualPayload {
  class: string;
  businessKey?: string | null;
  name?: string | null;
  sourceSystem?: string | null;
  properties?: Record<string, unknown>;
  expectedVersion?: number;
}

export interface GenerateResult {
  created: number;
  skipped: number;
  errors: string[];
  total: number;
}

export function listIndividuals(search?: string): Promise<OntologyIndividual[]> {
  return apiClient.get(wsPath("/individuals"), { params: search ? { search } : undefined });
}

/** 单查全量（列表聚合为薄投影不含 properties，详情弹窗补齐属性键值用） */
export function getIndividual(id: string): Promise<OntologyIndividual> {
  return apiClient.get(`${wsPath("/individuals")}/${encodeURIComponent(id)}`);
}

export function createIndividual(payload: IndividualPayload): Promise<OntologyIndividual> {
  return apiClient.post(wsPath("/individuals"), payload);
}

export function updateIndividual(
  id: string,
  payload: IndividualPayload
): Promise<OntologyIndividual> {
  return apiClient.put(`${wsPath("/individuals")}/${encodeURIComponent(id)}`, payload);
}

export function deleteIndividual(id: string): Promise<{ deleted: string }> {
  return apiClient.delete(`${wsPath("/individuals")}/${encodeURIComponent(id)}`);
}

export function generateIndividuals(payload: {
  class: string;
  rows: Record<string, unknown>[];
  businessKeyField?: string | null;
  sourceSystem?: string | null;
  mappings?: { sourceField: string; targetProperty: string }[];
}): Promise<GenerateResult> {
  return apiClient.post(`${wsPath("/individuals")}/generate`, payload);
}

/** 底座数据表目录（OM 契约裸响应，从资产创建弹窗候选） */
export interface CatalogTable {
  id: string;
  name: string;
  displayName?: string;
  fullyQualifiedName: string;
  description?: string;
  database?: { fullyQualifiedName?: string };
  owners?: { name?: string; displayName?: string }[];
  tags?: { tagFQN: string }[];
}

export async function listCatalogTables(limit = 500): Promise<CatalogTable[]> {
  const response = await metadataRequest<{ data?: CatalogTable[] }>(
    `/api/v1/tables?limit=${limit}&fields=owners,tags`
  );
  return (response as unknown as { data?: CatalogTable[] }).data ?? [];
}
