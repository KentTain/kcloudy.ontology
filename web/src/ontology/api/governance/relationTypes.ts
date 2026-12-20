/**
 * 术语关系类型注册表 API（C14 D2：可配置关系类型，OM 对等）
 *
 * 取数语义：list 为 {data} 包装读 .data；create 返回类型行（裸体）。
 */

import { apiClient } from "@/framework/api/client";

/** 注册表行（camelCase，provider 标识来源，systemDefined 禁删改） */
export interface RelationTypeItem {
  id: string;
  code: string;
  displayName: string;
  description?: string | null;
  inverse?: string | null;
  rdfPredicate?: string | null;
  characteristics: Record<string, unknown>;
  provider: string;
  systemDefined: boolean;
  usageCount: number;
}

export interface RelationTypeCreateBody {
  code: string;
  displayName: string;
  description?: string;
  inverse?: string;
  rdfPredicate?: string;
  characteristics?: Record<string, unknown>;
}

export async function listRelationTypes(): Promise<RelationTypeItem[]> {
  const response = await apiClient.get<{ data: RelationTypeItem[] }, { data: RelationTypeItem[] }>(
    "/ontology/api/v1/glossaryTermRelationTypes"
  );
  return response.data ?? [];
}

export function createRelationType(body: RelationTypeCreateBody) {
  return apiClient.post<RelationTypeItem, RelationTypeItem>(
    "/ontology/api/v1/glossaryTermRelationTypes",
    body
  );
}

/** 删除自定义类型（systemDefined 400 / 关系在用 409） */
export function deleteRelationType(code: string) {
  return apiClient.delete(`/ontology/api/v1/glossaryTermRelationTypes/${encodeURIComponent(code)}`);
}
