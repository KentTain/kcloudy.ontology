/**
 * 实体数据面 API（payload 内嵌 + 独立存储：样本/画像/joins/自定义指标/查询使用/事件轮询）
 *
 * 端点形态与后端 data_plane_controller / asset_data_plane_controller /
 * governance_data_plane_controller 对齐（OM 兼容契约）。
 */

import { apiClient } from "@/framework/api/client";

const BASE = "/ontology/api/v1";

/** 实体引用（ports/assets/usage 共用的最小引用形态） */
export interface EntityRef {
  id?: string;
  type?: string;
  fullyQualifiedName?: string;
}

// ------------------------------------------------------------------
// 样本数据（om_sample_data，整体替换）
// ------------------------------------------------------------------

export const SAMPLE_DATA_COLLECTIONS = ["tables", "topics", "containers", "searchIndexes"] as const;

export function getSampleData(
  collection: string,
  entityId: string
): Promise<Record<string, unknown>> {
  return apiClient
    .get<Record<string, unknown>, Record<string, unknown>>(
      `${BASE}/${collection}/${entityId}/sampleData`
    )
    .then((r) => r ?? {});
}

export function putSampleData(collection: string, entityId: string, rows: Record<string, unknown>) {
  return apiClient.put(`${BASE}/${collection}/${entityId}/sampleData`, rows);
}

export function deleteSampleData(collection: string, entityId: string) {
  return apiClient.delete(`${BASE}/${collection}/${entityId}/sampleData`);
}

// ------------------------------------------------------------------
// profiler 配置（payload 内嵌 section）
// ------------------------------------------------------------------

/** entityType → payload section 名（后端注册表对齐） */
export const PROFILER_CONFIG_SECTION: Record<string, string> = {
  table: "tableProfilerConfig",
  databaseSchema: "databaseSchemaProfilerConfig",
};

export function getProfilerConfig(collection: string, entityId: string, section: string) {
  return apiClient
    .get<Record<string, unknown> | null, Record<string, unknown> | null>(
      `${BASE}/${collection}/${entityId}/${section}`
    )
    .then((r) => r ?? null);
}

export function putProfilerConfig(
  collection: string,
  entityId: string,
  section: string,
  body: Record<string, unknown>
) {
  return apiClient.put<Record<string, unknown>, Record<string, unknown>>(
    `${BASE}/${collection}/${entityId}/${section}`,
    body
  );
}

export function deleteProfilerConfig(collection: string, entityId: string, section: string) {
  return apiClient.delete(`${BASE}/${collection}/${entityId}/${section}`);
}

// ------------------------------------------------------------------
// 画像查询（table 专属：fqn 路径）
// ------------------------------------------------------------------

export interface ProfileEntry {
  profiledAt?: string;
  columnName?: string;
  [metric: string]: unknown;
}

/** 画像时间窗（epoch 毫秒，对齐后端 startTs/endTs Query 别名） */
export interface ProfileTimeRange {
  startTs?: number;
  endTs?: number;
}

export function getLatestTableProfile(tableFqn: string): Promise<ProfileEntry | null> {
  return apiClient.get<ProfileEntry, ProfileEntry>(
    `${BASE}/tables/${encodeURIComponent(tableFqn)}/tableProfile/latest`
  );
}

export function listTableProfiles(
  tableFqn: string,
  limit = 10,
  range?: ProfileTimeRange
): Promise<ProfileEntry[]> {
  return apiClient
    .get<{ data: ProfileEntry[] }, { data: ProfileEntry[] }>(
      `${BASE}/tables/${encodeURIComponent(tableFqn)}/tableProfile`,
      {
        params: { limit, ...range },
      }
    )
    .then((r) => r.data ?? []);
}

export function listColumnProfiles(
  tableFqn: string,
  limit = 20,
  range?: ProfileTimeRange
): Promise<ProfileEntry[]> {
  return apiClient
    .get<{ data: ProfileEntry[] }, { data: ProfileEntry[] }>(
      `${BASE}/tables/${encodeURIComponent(tableFqn)}/columnProfile`,
      {
        params: { limit, ...range },
      }
    )
    .then((r) => r.data ?? []);
}

// ------------------------------------------------------------------
// joins / customMetric（payload 内嵌，table 专属）
// ------------------------------------------------------------------

export function putTableJoins(tableId: string, body: Record<string, unknown>) {
  return apiClient.put(`${BASE}/tables/${tableId}/joins`, body);
}

// ------------------------------------------------------------------
// 管线可观测（payload 内嵌 section，table 专属）
// ------------------------------------------------------------------

/** 单条管线观测条目（pipelineFqn + 最近状态概要） */
export interface PipelineObservabilityEntry {
  pipelineFqn?: string;
  pipelineType?: string;
  [key: string]: unknown;
}

export function getPipelineObservability(tableId: string): Promise<PipelineObservabilityEntry[]> {
  return apiClient
    .get<PipelineObservabilityEntry[], PipelineObservabilityEntry[]>(
      `${BASE}/tables/${tableId}/pipelineObservability`
    )
    .then((r) => r ?? []);
}

export function putTableCustomMetric(tableId: string, body: Record<string, unknown>) {
  return apiClient.put(`${BASE}/tables/${tableId}/customMetric`, body);
}

export function deleteTableCustomMetric(tableId: string, metricName: string, columnName?: string) {
  const suffix = columnName
    ? `/${encodeURIComponent(columnName)}/${encodeURIComponent(metricName)}`
    : `/${encodeURIComponent(metricName)}`;
  return apiClient.delete(`${BASE}/tables/${tableId}/customMetric${suffix}`);
}

// ------------------------------------------------------------------
// query 使用统计（usageOf 边；entity refs 数组）
// ------------------------------------------------------------------

export interface QueryAsset {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  query?: string;
  queryType?: string;
  duration?: number;
  [key: string]: unknown;
}

export function listQueries(limit = 50): Promise<QueryAsset[]> {
  return apiClient
    .get<{ data: QueryAsset[] }, { data: QueryAsset[] }>(`${BASE}/queries`, { params: { limit } })
    .then((r) => r.data ?? []);
}

/** 创建查询资产（D12：QueryCreate——SQL 必填，name 缺省由 SQL 文本派生，无父容器） */
export interface CreateQueryBody {
  name?: string;
  query: string;
  displayName?: string;
  description?: string;
}

export async function createQuery(body: CreateQueryBody): Promise<QueryAsset> {
  const response = await apiClient.post<QueryAsset, QueryAsset>(`${BASE}/queries`, body);
  return response;
}

export function addQueryUsage(queryId: string, entityRefs: EntityRef[]) {
  return apiClient.put(`${BASE}/queries/${queryId}/usage`, entityRefs);
}

export function removeQueryUsage(queryId: string, entityRefs: EntityRef[]) {
  return apiClient.delete(`${BASE}/queries/${queryId}/usage`, { data: entityRefs });
}

// ------------------------------------------------------------------
// 变更事件轮询（与 SSE 同源）
// ------------------------------------------------------------------

export interface ChangeEvent {
  id?: string;
  entityType?: string;
  eventType?: string;
  entityId?: string;
  [key: string]: unknown;
}

export function listChangeEvents(params: {
  limit?: number;
  after?: string;
  entityType?: string;
  eventType?: string;
}): Promise<ChangeEvent[]> {
  return apiClient
    .get<{ data: ChangeEvent[] }, { data: ChangeEvent[] }>(`${BASE}/events`, { params })
    .then((r) => r.data ?? []);
}
