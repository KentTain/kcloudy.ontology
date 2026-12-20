import { request } from "../metadata-client";
import {
  type DataInsightCustomChartResult,
  type DomainListParams,
  type DomainListResult,
  type DomainSearchResponse,
  type FeedListParams,
  type FeedListResponse,
  type KpiListForHomeResponse,
  type KpiResult,
  type KpiResultResponse,
  type MyDataQueryFilter,
  type MyDataSearchParams,
  type MyDataSearchResponse,
  type SearchAggregations,
  SystemChartType,
  type TotalDataAssetsChartParams,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 10;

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

    query.set(key, Array.isArray(value) ? value.join(",") : String(value));
  });

  return query.toString();
}

function normalizeAggregations(aggregations?: SearchAggregations): SearchAggregations | undefined {
  if (!aggregations) {
    return undefined;
  }

  return Object.fromEntries(
    Object.entries(aggregations).map(([key, value]) => [key.replace(/^sterms#/, ""), value])
  );
}

function normalizeSearchResponse(response: MyDataSearchResponse): MyDataSearchResponse {
  return {
    ...response,
    aggregations: normalizeAggregations(response.aggregations),
    hits: {
      ...response.hits,
      hits: response.hits.hits.map((hit) => ({
        ...hit,
        _source: {
          ...hit._source,
          entityType: hit._source.entityType ?? hit._source.type,
          type: hit._source.type ?? hit._source.entityType,
        },
      })),
    },
  };
}

function buildSearchQuery(params: MyDataSearchParams): string {
  const query = new URLSearchParams(
    buildQuery({
      q: params.query ?? "",
      index: Array.isArray(params.index) ? params.index.join(",") : params.index,
      from: params.from ?? ((params.page ?? 1) - 1) * (params.size ?? DEFAULT_PAGE_SIZE),
      size: params.size ?? DEFAULT_PAGE_SIZE,
      deleted: params.deleted ?? false,
      query_filter: params.queryFilter ? JSON.stringify(params.queryFilter) : undefined,
      sort_field: params.sortField,
      sort_order: params.sortOrder,
      track_total_hits: params.trackTotalHits,
      fetch_source: params.fetchSource,
    })
  );

  for (const field of params.excludeSourceFields ?? []) {
    query.append("exclude_source_fields", field);
  }

  return query.toString();
}

function buildDomainSearchQuery(params: DomainListParams): string {
  const page = params.page ?? 1;
  const size = params.size ?? DEFAULT_PAGE_SIZE;

  return buildQuery({
    q: params.query ?? "",
    index: "domain",
    from: (page - 1) * size,
    size,
    deleted: params.deleted ?? false,
    track_total_hits: true,
  });
}

function encodeFqn(fqn: string): string {
  return encodeURIComponent(fqn);
}

function normalizeFeedFilterType(filterType: FeedListParams["filterType"]) {
  return !filterType || filterType === "ALL" ? undefined : filterType;
}

export const myData = {
  getLatestKpiResult: (fqn: string) =>
    request<KpiResult>(`${API_PREFIX}/kpi/${encodeFqn(fqn)}/latestKpiResult`),
  getTotalDataAssetsChart: (params: TotalDataAssetsChartParams) =>
    request<DataInsightCustomChartResult>(
      `${API_PREFIX}/analytics/dataInsights/system/charts/name/${SystemChartType.TotalDataAssets}/data?${buildQuery(params)}`
    ),
  listDomains: async ({
    deleted,
    page = 1,
    query = "",
    signal,
    size = DEFAULT_PAGE_SIZE,
  }: DomainListParams): Promise<DomainListResult> => {
    const response = await request<DomainSearchResponse>(
      `${API_PREFIX}/search/query?${buildDomainSearchQuery({
        deleted,
        page,
        query,
        size,
      })}`,
      { signal }
    );

    return {
      items: response.hits.hits.map((hit) => ({
        ...hit._source,
        id: hit._source.id ?? hit._id,
      })),
      page,
      size,
      total: response.hits.total.value,
    };
  },
  listFeeds: (params: FeedListParams = {}) =>
    request<FeedListResponse>(
      `${API_PREFIX}/feed?${buildQuery({
        after: params.after,
        type: params.type ?? "Conversation",
        filterType: normalizeFeedFilterType(params.filterType),
        limit: params.limit ?? DEFAULT_PAGE_SIZE,
        taskStatus: params.taskStatus,
        userId: params.userId,
      })}`,
      { signal: params.signal }
    ),
  listKpiResults: (
    fqn: string,
    params: { endTs: number; orderBy?: "ASC" | "DESC"; startTs: number }
  ) =>
    request<KpiResultResponse>(
      `${API_PREFIX}/kpi/${encodeFqn(fqn)}/kpiResult?${buildQuery({
        startTs: params.startTs,
        endTs: params.endTs,
        orderBy: params.orderBy ?? "ASC",
      })}`
    ),
  listKpis: (params?: { fields?: string; limit?: number }) =>
    request<KpiListForHomeResponse>(
      `${API_PREFIX}/kpi?${buildQuery({
        fields: params?.fields ?? "dataInsightChart,startDate,endDate,metricType",
        limit: params?.limit ?? 100,
      })}`
    ),
  searchAssetAggregations: async (params: Omit<MyDataSearchParams, "size">) =>
    normalizeSearchResponse(
      await request<MyDataSearchResponse>(
        `${API_PREFIX}/search/query?${buildSearchQuery({
          ...params,
          fetchSource: false,
          size: 0,
          trackTotalHits: true,
        })}`
      )
    ),
  searchAssets: async (params: MyDataSearchParams) =>
    normalizeSearchResponse(
      await request<MyDataSearchResponse>(`${API_PREFIX}/search/query?${buildSearchQuery(params)}`)
    ),
  searchSuggestions: async (query: string, size = 15, queryFilter?: MyDataQueryFilter) =>
    normalizeSearchResponse(
      await request<MyDataSearchResponse>(
        `${API_PREFIX}/search/query?${buildSearchQuery({
          index: "dataAsset",
          query,
          queryFilter,
          deleted: false,
          excludeSourceFields: ["columns", "queries", "columnNames"],
          size,
        })}`
      )
    ),
};
