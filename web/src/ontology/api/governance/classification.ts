/**
 * classification 治理域 API（OM 兼容契约）
 */

import { apiClient } from "@/framework/api/client";
import type { OmListResponse } from "@/ontology/types";

/** 分类实体（payload 携带 mutuallyExclusive） */
export interface Classification {
  id: string;
  name: string;
  fullyQualifiedName: string;
  description?: string;
  mutuallyExclusive?: boolean;
}

/** 标签实体 */
export interface Tag {
  id: string;
  name: string;
  fullyQualifiedName: string;
  description?: string;
  classification?: { fullyQualifiedName?: string };
}

export async function listClassifications(limit = 100): Promise<Classification[]> {
  const response = await apiClient.get<
    OmListResponse<Classification>,
    OmListResponse<Classification>
  >("/ontology/api/v1/classifications", { params: { limit } });
  return response.data ?? [];
}

export function createClassification(body: {
  name: string;
  description?: string;
  mutuallyExclusive?: boolean;
}) {
  return apiClient.post("/ontology/api/v1/classifications", body);
}

export function deleteClassification(id: string) {
  return apiClient.delete(`/ontology/api/v1/classifications/${id}`);
}

export async function listTags(limit = 500): Promise<Tag[]> {
  const response = await apiClient.get<OmListResponse<Tag>, OmListResponse<Tag>>(
    "/ontology/api/v1/tags",
    {
      params: { limit },
    }
  );
  return response.data ?? [];
}

export function createTag(body: { name: string; classification: string; description?: string }) {
  return apiClient.post("/ontology/api/v1/tags", body);
}

export function deleteTag(id: string) {
  return apiClient.delete(`/ontology/api/v1/tags/${id}`);
}
