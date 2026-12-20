/**
 * 自定义属性定义 API（C10 余项 B3，add-ontology-c10-remaining 组 4）：
 * /types 域路由（裸数组/裸体契约），propertyType 6 型 string/int/boolean/
 * markdown/enum/date；值读写仍走实体 PATCH 顶层键（entityEngine）。
 */

import { apiClient } from "@/framework/api/client";

export interface CustomPropertyTypeConfig {
  /** enum 选项 */
  options?: string[];
  /** string/markdown 长度上限 */
  maxLength?: number;
}

export interface CustomPropertyDefinition {
  id: string;
  entityType: string;
  name: string;
  displayName?: string | null;
  description?: string | null;
  propertyType: { name: string; config: CustomPropertyTypeConfig };
  createdBy?: string | null;
  updatedAt?: string | null;
}

export interface CustomPropertyInput {
  entityType: string;
  name: string;
  displayName?: string;
  description?: string;
  propertyType: string;
  config?: CustomPropertyTypeConfig;
}

/** 定义列表（entityType 过滤；/types 为裸数组端点——Array.isArray 防御） */
export async function listCustomPropertyDefinitions(
  entityType?: string
): Promise<CustomPropertyDefinition[]> {
  const body = await apiClient.get("/ontology/api/v1/types", {
    params: entityType ? { entityType } : {},
  });
  return Array.isArray(body) ? (body as CustomPropertyDefinition[]) : [];
}

export function createCustomPropertyDefinition(input: CustomPropertyInput) {
  return apiClient.post("/ontology/api/v1/types", input);
}

export function updateCustomPropertyDefinition(
  propertyId: string,
  changes: Partial<CustomPropertyInput>
) {
  return apiClient.put(`/ontology/api/v1/types/${propertyId}`, changes);
}

export function deleteCustomPropertyDefinition(propertyId: string) {
  return apiClient.delete(`/ontology/api/v1/types/${propertyId}`);
}
