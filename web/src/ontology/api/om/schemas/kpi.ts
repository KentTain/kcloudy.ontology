import type { JsonPatchOperation } from "./user";

export enum KpiTargetType {
  Number = "NUMBER",
  Percentage = "PERCENTAGE",
}

export enum DataInsightChart {
  NumberOfDataAssetWithDescriptionKpi = "number_of_data_asset_with_description_kpi",
  NumberOfDataAssetWithOwnerKpi = "number_of_data_asset_with_owner_kpi",
  PercentageOfDataAssetWithDescriptionKpi = "percentage_of_data_asset_with_description_kpi",
  PercentageOfDataAssetWithOwnerKpi = "percentage_of_data_asset_with_owner_kpi",
}

export type KpiChartType = "description" | "owner" | "totalAssets" | "glossaryTerms";

export interface KpiEntityReference {
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  href?: string;
  id?: string;
  name?: string;
  type?: string;
}

export interface Kpi {
  dataInsightChart?: KpiEntityReference & {
    fullyQualifiedName?: DataInsightChart | string;
  };
  description?: string;
  displayName?: string;
  endDate?: number;
  fullyQualifiedName?: string;
  id: string;
  /** 快照统计维度键（totalAssets/glossaryTerms/...）——评估任务按此读快照值 */
  metric?: string;
  metricType?: KpiTargetType;
  name: string;
  startDate?: number;
  targetValue?: number;
}

export interface CreateKpiRequest {
  /** 覆盖率族目标绑系统图表；总量族目标（totalAssets/glossaryTerms）不绑 */
  dataInsightChart?: DataInsightChart;
  description: string;
  displayName?: string;
  domains?: string[];
  endDate: number;
  /** 快照统计维度键——评估任务按此读快照值 */
  metric?: string;
  metricType: KpiTargetType;
  name: string;
  owners?: KpiEntityReference[];
  startDate: number;
  targetValue: number;
}

export interface KpiListResponse {
  data?: Kpi[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export interface KpiResult {
  count?: number;
  day?: number;
  endDate?: number;
  kpiFqn?: string;
  kpiName?: string;
  metricType?: KpiTargetType;
  startDate?: number;
  targetResult?: KpiTarget[];
  targetValue?: number;
  timestamp?: number;
  value?: number;
}

export interface KpiTarget {
  name: string;
  targetMet?: boolean;
  value: string;
}

export interface KpiResultPoint {
  count: number;
  day: number;
  group?: string;
  metric?: string;
  term?: string;
}

export interface KpiResultResponse {
  results: KpiResultPoint[];
}

export type KpiPatchOperation = JsonPatchOperation;
