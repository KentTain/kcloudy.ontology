/**
 * metric 治理域 API（OM 兼容契约）
 */

import { apiClient } from "@/framework/api/client";
import type { OmListResponse } from "@/ontology/types";

/** 指标实体（元数据定义，无计算执行） */
export interface Metric {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  description?: string;
  metricType?: string;
  unitOfMeasurement?: string;
  granularity?: string;
  expression?: string;
}

export async function listMetrics(limit = 200): Promise<Metric[]> {
  const response = await apiClient.get<OmListResponse<Metric>, OmListResponse<Metric>>(
    "/ontology/api/v1/metrics",
    {
      params: { limit },
    }
  );
  return response.data ?? [];
}

export function createMetric(body: {
  name: string;
  displayName?: string;
  metricType?: string;
  unitOfMeasurement?: string;
  granularity?: string;
  expression?: string;
  description?: string;
}) {
  return apiClient.post("/ontology/api/v1/metrics", body);
}

export function deleteMetric(id: string) {
  return apiClient.delete(`/ontology/api/v1/metrics/${id}`);
}
