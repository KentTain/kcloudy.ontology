import { request } from "../metadata-client";
import type {
  DataInsightAggregateParams,
  DataInsightAggregateResult,
  DataInsightCustomChartResult,
  DataInsightSystemChartParams,
  SystemChartType,
} from "../schemas";

const API_PREFIX = "/api/v1";

function buildQuery(params: object): string {
  const query = new URLSearchParams();

  Object.entries(params as Record<string, unknown>).forEach(([key, value]) => {
    if (
      value === undefined ||
      value === null ||
      value === "" ||
      (Array.isArray(value) && value.length === 0)
    ) {
      return;
    }

    if (Array.isArray(value)) {
      query.set(key, value.join(","));
      return;
    }

    query.set(key, String(value));
  });

  return query.toString();
}

export const dataInsights = {
  getAggregateChartData: (params: DataInsightAggregateParams) =>
    request<DataInsightAggregateResult>(
      `${API_PREFIX}/analytics/dataInsights/charts/aggregate?${buildQuery(params)}`
    ),
  getChartPreviewByName: (name: SystemChartType, params: DataInsightSystemChartParams) =>
    request<DataInsightCustomChartResult>(
      `${API_PREFIX}/analytics/dataInsights/system/charts/name/${name}/data?${buildQuery(params)}`
    ),
  getMultiChartsPreviewByName: (
    chartNames: SystemChartType[],
    params: DataInsightSystemChartParams
  ) =>
    request<Record<SystemChartType, DataInsightCustomChartResult>>(
      `${API_PREFIX}/analytics/dataInsights/system/charts/listChartData?${buildQuery({
        ...params,
        chartNames,
      })}`
    ),
};
