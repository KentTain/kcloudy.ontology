/** 管线数据面投影类型（工作流详情页批 B：状态行/统计/趋势/可观测/任务清单） */

/** 执行批次状态行（om_pipeline_run 出站 _run_row 形态） */
export interface PipelineStatusRow {
  endedAt?: string | null;
  executionStatus?: string | null;
  logRef?: string | null;
  runId: string;
  timestamp?: number | null;
}

/** 执行统计（GET /pipelines/metrics 出站） */
export interface PipelineMetricsSummary {
  failed: number;
  pending: number;
  skipped: number;
  successful: number;
  totalRuns: number;
}

/** 执行趋势单日聚合点 */
export interface PipelineTrendPoint {
  date: string;
  failed: number;
  pending: number;
  skipped: number;
  successful: number;
  totalRuns: number;
}

export interface PipelineExecutionTrendResponse {
  data: PipelineTrendPoint[];
  dataAvailable: boolean;
}

/** 运行时长趋势单日聚合点（ms） */
export interface PipelineRuntimeTrendPoint {
  avgRuntime: number;
  date: string;
  maxRuntime: number;
  minRuntime: number;
}

export interface PipelineRuntimeTrendResponse {
  data: PipelineRuntimeTrendPoint[];
  dataAvailable: boolean;
}

/** 可观测聚合条目（表 payload.pipelineObservability 命中该管线） */
export interface PipelineObservabilityEntry {
  [key: string]: unknown;
}

export interface PipelineObservabilityTable {
  entries: PipelineObservabilityEntry[];
  tableFqn?: string;
  tableId?: string;
}

export interface PipelineObservabilityResponse {
  data: PipelineObservabilityTable[];
  dataAvailable: boolean;
}

/** 任务清单条目（管线实体 payload.tasks OM 原生数组元素） */
export interface PipelineTaskItem {
  description?: string;
  displayName?: string;
  downstreamArtifacts?: unknown[];
  name: string;
  [key: string]: unknown;
}

export interface PipelineTasksResponse {
  data: PipelineTaskItem[];
}

/** 状态列表信封（时间窗参数消费） */
export interface PipelineStatusListResponse {
  data: PipelineStatusRow[];
  paging?: { total?: number };
}

export interface PipelineStatusWindowParams {
  endTs?: number;
  limit?: number;
  startTs?: number;
}

export interface PipelineTrendParams {
  endTs?: number;
  pipelineFqn?: string;
  startTs?: number;
}
