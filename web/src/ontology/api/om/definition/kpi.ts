import { request } from "../metadata-client";
import type {
  CreateKpiRequest,
  Kpi,
  KpiListResponse,
  KpiPatchOperation,
  KpiResult,
  KpiResultResponse,
} from "../schemas";

const API_PREFIX = "/api/v1";

function buildQuery(params: Record<string, unknown>): string {
  const query = new URLSearchParams();

  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "") {
      return;
    }

    query.set(key, Array.isArray(value) ? value.join(",") : String(value));
  });

  return query.toString();
}

function encodeFqn(fqn: string): string {
  return encodeURIComponent(fqn);
}

export const kpi = {
  create: (data: CreateKpiRequest) =>
    request<Kpi>(`${API_PREFIX}/kpi`, {
      body: JSON.stringify(data),
      method: "POST",
    }),
  delete: (id: string) =>
    request<void>(`${API_PREFIX}/kpi/${encodeFqn(id)}`, {
      method: "DELETE",
    }),
  getByName: (fqn: string, fields?: string) =>
    request<Kpi>(`${API_PREFIX}/kpi/name/${encodeFqn(fqn)}?${buildQuery({ fields })}`),
  getLatestResult: (fqn: string) =>
    request<KpiResult>(`${API_PREFIX}/kpi/${encodeFqn(fqn)}/latestKpiResult`),
  getResult: (fqn: string, params: { endTs: number; orderBy?: "ASC" | "DESC"; startTs: number }) =>
    request<KpiResultResponse>(
      `${API_PREFIX}/kpi/${encodeFqn(fqn)}/kpiResult?${buildQuery({
        ...params,
        orderBy: params.orderBy ?? "ASC",
      })}`
    ),
  list: (params?: { after?: string; before?: string; fields?: string; limit?: number }) =>
    request<KpiListResponse>(
      `${API_PREFIX}/kpi?${buildQuery({
        fields: params?.fields ?? "startDate,endDate,targetValue,dataInsightChart,metricType",
        limit: params?.limit ?? 100,
        before: params?.before,
        after: params?.after,
      })}`
    ),
  update: (id: string, patch: KpiPatchOperation[]) =>
    request<Kpi>(`${API_PREFIX}/kpi/${encodeFqn(id)}`, {
      body: JSON.stringify(patch),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
};
