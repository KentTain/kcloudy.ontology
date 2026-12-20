/**
 * 摄取管线 API（OM 兼容契约；执行态在 metadata_ingestion 模块）
 */

import { apiClient } from "@/framework/api/client";
import type { OmListResponse } from "@/ontology/types";

/** 摄取管线 */
export interface IngestionPipeline {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  description?: string;
  pipelineType?: string;
  /** 所属服务引用（OM EntityReference 子集；新建管线可携带） */
  service?: { id?: string; type?: string; name?: string; fullyQualifiedName?: string };
  sourceConfig?: Record<string, unknown>;
  startDate?: string;
  endDate?: string;
  /** 运维开关（toggleIngestion 翻转） */
  enabled?: boolean;
  /** 调度配置（向导频率翻译 cron；manual 为空串） */
  airflowConfig?: { scheduleInterval?: string };
  /** 执行超时（秒） */
  timeout?: number;
  /** 部署状态（deploy 置位） */
  deployed?: boolean;
  /** 运行状态（tasks store 回写；最近一次概要） */
  pipelineStatuses?: { runId?: string; state?: string; startDate?: string; endDate?: string }[];
}

export async function listIngestionPipelines(limit = 200): Promise<IngestionPipeline[]> {
  const response = await apiClient.get<
    OmListResponse<IngestionPipeline>,
    OmListResponse<IngestionPipeline>
  >("/ontology/api/v1/ingestionPipelines", { params: { limit } });
  return response.data ?? [];
}

export function createIngestionPipeline(body: Record<string, unknown>) {
  return apiClient.post("/ontology/api/v1/ingestionPipelines", body);
}

/** 编辑保存（OM PUT upsert 语义：body 携带 fullyQualifiedName 命中即整体更新） */
export function updateIngestionPipeline(body: Record<string, unknown>) {
  return apiClient.put("/ontology/api/v1/ingestionPipelines", body);
}

export function deleteIngestionPipeline(id: string) {
  return apiClient.delete(`/ontology/api/v1/ingestionPipelines/${id}`);
}

/** 触发执行（console 入口，与 OM 形态 trigger 共用执行器） */
export function triggerPipelineRun(id: string) {
  return apiClient.post(`/ontology/console/v1/ingestion-pipelines/${id}/trigger`);
}

// ------------------------------------------------------------------
// OM 形态运维端点（/ontology/api/v1/ingestionPipelines 下 ops 子面）
// ------------------------------------------------------------------

const OPS_BASE = "/ontology/api/v1/ingestionPipelines";

/** 连接器激活台账项（探测 extras 依赖可导入性，只读幂等） */
export interface ConnectorStatus {
  name: string;
  category: string;
  extras: string;
  status: "ready" | "missing";
  missingDeps: string[];
  installHint: string;
}

/** 连接器台账（98 项全覆盖；就绪徽标数据源） */
export async function listConnectors(): Promise<ConnectorStatus[]> {
  const response = await apiClient.get<{ data: ConnectorStatus[] }, { data: ConnectorStatus[] }>(
    `${OPS_BASE}/connectors`
  );
  return response.data ?? [];
}

/** 部署（幂等置 deployed，版本递增） */
export function deployPipeline(pipelineKey: string) {
  return apiClient.post(`${OPS_BASE}/deploy/${encodeURIComponent(pipelineKey)}`);
}

/** 批量部署（body 为管线 id/键数组） */
export function bulkDeployPipelines(pipelineKeys: string[]) {
  return apiClient.post(`${OPS_BASE}/bulk/deploy`, pipelineKeys);
}

/** 启用/暂停摄取（翻转 enabled，返回更新后实体） */
export function togglePipelineIngestion(pipelineKey: string) {
  return apiClient.post(`${OPS_BASE}/toggleIngestion/${encodeURIComponent(pipelineKey)}`);
}

/** 终止运行中的 run（幂等） */
export function killPipelineRuns(pipelineKey: string) {
  return apiClient.post(`${OPS_BASE}/kill/${encodeURIComponent(pipelineKey)}`);
}

/** run 状态列表（数据库为准） */
export interface PipelineRunStatus {
  runId: string;
  timestamp?: number;
  executionStatus?: {
    name?: string;
    executionStatus?: string;
    startTime?: number;
    endTime?: number;
  }[];
  [key: string]: unknown;
}

export function listPipelineStatus(fqn: string, limit = 10): Promise<PipelineRunStatus[]> {
  return apiClient
    .get<{ data: PipelineRunStatus[] }, { data: PipelineRunStatus[] }>(
      `${OPS_BASE}/${encodeURIComponent(fqn)}/pipelineStatus`,
      {
        params: { limit },
      }
    )
    .then((r) => r.data ?? []);
}

export function deletePipelineRun(fqn: string, runId: string): Promise<void> {
  return apiClient.delete<void, void>(
    `${OPS_BASE}/${encodeURIComponent(fqn)}/pipelineStatus/${encodeURIComponent(runId)}`
  );
}

// ------------------------------------------------------------------
// 运行统计聚合（OM /pipelines/metrics|executionTrend；insights tab 用）
// ------------------------------------------------------------------

/** 状态计数概要（OM 四态归一，未知状态只计 totalRuns） */
export interface PipelineMetrics {
  totalRuns: number;
  successful: number;
  failed: number;
  pending: number;
  skipped: number;
}

export function getPipelineMetrics(pipelineFqn: string): Promise<PipelineMetrics> {
  return apiClient.get<PipelineMetrics, PipelineMetrics>("/ontology/api/v1/pipelines/metrics", {
    params: { pipelineFqn },
  });
}

/** 按天成功/失败趋势点 */
export interface ExecutionTrendPoint {
  date: string;
  totalRuns: number;
  successful: number;
  failed: number;
  pending: number;
  skipped: number;
}

export function getPipelineExecutionTrend(
  pipelineFqn: string
): Promise<{ data: ExecutionTrendPoint[]; dataAvailable: boolean }> {
  return apiClient.get<
    { data: ExecutionTrendPoint[]; dataAvailable: boolean },
    { data: ExecutionTrendPoint[]; dataAvailable: boolean }
  >("/ontology/api/v1/pipelines/executionTrend", { params: { pipelineFqn } });
}

// ------------------------------------------------------------------
// 日志（正文落 MinIO；last 取最新有日志的 run）
// ------------------------------------------------------------------

export interface LogSummary {
  runId: string;
  status?: string;
  startedAt?: string | null;
  endedAt?: string | null;
  logRef?: string | null;
}

export function listPipelineLogs(fqn: string): Promise<LogSummary[]> {
  return apiClient
    .get<{ data: LogSummary[] }, { data: LogSummary[] }>(
      `${OPS_BASE}/logs/${encodeURIComponent(fqn)}`
    )
    .then((r) => r.data ?? []);
}

/** 读取指定 run 日志正文（纯文本；日志已过期返回 404） */
export function getPipelineLog(fqn: string, runId: string): Promise<string> {
  return apiClient
    .get<string>(`${OPS_BASE}/logs/${encodeURIComponent(fqn)}/${encodeURIComponent(runId)}`, {
      responseType: "text",
      transformResponse: [(data) => data],
    })
    .then((r) => (typeof r === "string" ? r : String(r ?? "")));
}

/** 读取最近一次日志正文（after 为字符偏移，支持增量拉取） */
export function getLastPipelineLog(fqn: string, after = 0): Promise<string> {
  return apiClient
    .get<string>(`${OPS_BASE}/logs/${encodeURIComponent(fqn)}/last`, {
      params: { after },
      responseType: "text",
      transformResponse: [(data) => data],
    })
    .then((r) => (typeof r === "string" ? r : String(r ?? "")));
}

/** 进度流订阅路径（fetch 流式；Last-Event-ID 续读由调用方传头） */
export function pipelineProgressStreamPath(fqn: string, runId: string): string {
  return `${OPS_BASE}/progress/${encodeURIComponent(fqn)}/stream/${encodeURIComponent(runId)}`;
}

/** 日志流订阅路径 */
export function pipelineLogStreamPath(fqn: string, runId: string): string {
  return `${OPS_BASE}/logs/${encodeURIComponent(fqn)}/stream/${encodeURIComponent(runId)}`;
}
