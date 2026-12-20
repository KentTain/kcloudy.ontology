import { request } from "../metadata-client";
import type {
  PipelineExecutionTrendResponse,
  PipelineMetricsSummary,
  PipelineObservabilityResponse,
  PipelineRuntimeTrendResponse,
  PipelineStatusListResponse,
  PipelineStatusWindowParams,
  PipelineTasksResponse,
  PipelineTrendParams,
} from "../schemas";

const API_PREFIX = "/api/v1";

function withQuery(path: string, params: Record<string, unknown>) {
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    searchParams.set(key, String(value));
  }
  const query = searchParams.toString();
  return query ? `${path}?${query}` : path;
}

/**
 * 管线数据面客户端（工作流详情页批 B）。
 * 工作流行点击按采集管线 FQN 进入：B0 起 status/tasks/observability 资产
 * 未命中自动回退采集管线解析，执行统计与趋势按 pipeline_fqn 字符串聚合；
 * 详情页头身份复用 settingsServices.getIngestionPipelineByFqn（既有）。
 */
export const pipeline = {
  getPipelineExecutionTrend: (params: PipelineTrendParams = {}, signal?: AbortSignal) =>
    request<PipelineExecutionTrendResponse>(
      withQuery(`${API_PREFIX}/pipelines/executionTrend`, {
        endTs: params.endTs,
        pipeline_fqn: params.pipelineFqn,
        startTs: params.startTs,
      }),
      { signal }
    ),
  getPipelineMetrics: (params: PipelineTrendParams = {}, signal?: AbortSignal) =>
    request<PipelineMetricsSummary>(
      withQuery(`${API_PREFIX}/pipelines/metrics`, {
        endTs: params.endTs,
        pipeline_fqn: params.pipelineFqn,
        startTs: params.startTs,
      }),
      { signal }
    ),
  getPipelineObservability: (fqn: string, signal?: AbortSignal) =>
    request<PipelineObservabilityResponse>(
      `${API_PREFIX}/pipelines/name/${encodeURIComponent(fqn)}/observability`,
      { signal }
    ),
  getPipelineRuntimeTrend: (params: PipelineTrendParams = {}, signal?: AbortSignal) =>
    request<PipelineRuntimeTrendResponse>(
      withQuery(`${API_PREFIX}/pipelines/runtimeTrend`, {
        endTs: params.endTs,
        pipeline_fqn: params.pipelineFqn,
        startTs: params.startTs,
      }),
      { signal }
    ),
  getPipelineTasks: (fqn: string, signal?: AbortSignal) =>
    request<PipelineTasksResponse>(
      `${API_PREFIX}/pipelines/name/${encodeURIComponent(fqn)}/tasks`,
      { signal }
    ),
  listPipelineStatus: (fqn: string, params: PipelineStatusWindowParams = {}, signal?: AbortSignal) =>
    request<PipelineStatusListResponse>(
      withQuery(`${API_PREFIX}/pipelines/${encodeURIComponent(fqn)}/status`, {
        endTs: params.endTs,
        limit: params.limit,
        startTs: params.startTs,
      }),
      { signal }
    ),
};
