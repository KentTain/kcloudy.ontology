import { request } from "../metadata-client";
import type {
  MetadataAsset,
  SearchAggregateBody,
  SearchAggregateParams,
  SearchQueryParams,
  SearchResponse,
  SearchResponseLike,
} from "../schemas";

const API_PREFIX = "/api/v1";

function getSearchIndexParam(index: string | string[]): string {
  return Array.isArray(index) ? index.join(",") : index;
}

function normalizeAggregations<T extends { aggregations?: Record<string, unknown> }>(
  response: T
): T {
  if (!response.aggregations) {
    return response;
  }

  return {
    ...response,
    aggregations: Object.fromEntries(
      Object.entries(response.aggregations).map(([key, value]) => [
        key.replace(/^sterms#/, ""),
        value,
      ])
    ),
  };
}

function appendJsonParam(
  searchParams: URLSearchParams,
  key: string,
  value: Record<string, unknown> | string | undefined
) {
  if (value === undefined) {
    return;
  }

  searchParams.set(key, typeof value === "string" ? value : JSON.stringify(value));
}

function buildQueryParams(params: SearchQueryParams): string {
  const searchParams = new URLSearchParams();

  searchParams.set("q", params.query ?? "");
  searchParams.set("index", getSearchIndexParam(params.index));
  searchParams.set("from", String(params.from ?? 0));
  searchParams.set("size", String(params.size ?? 10));
  searchParams.set("deleted", String(params.deleted ?? false));
  appendJsonParam(searchParams, "query_filter", params.queryFilter);
  appendJsonParam(searchParams, "post_filter", params.postFilter);

  if (params.sortField) {
    searchParams.set("sort_field", params.sortField);
  }
  if (params.sortOrder) {
    searchParams.set("sort_order", params.sortOrder);
  }
  if (params.trackTotalHits !== undefined) {
    searchParams.set("track_total_hits", String(params.trackTotalHits));
  }
  if (params.includeTopHit !== undefined) {
    searchParams.set("include_top_hit", String(params.includeTopHit));
  }
  if (params.fetchSource !== undefined) {
    searchParams.set("fetch_source", String(params.fetchSource));
  }
  for (const field of params.includeSourceFields ?? []) {
    searchParams.append("include_source_fields", field);
  }
  for (const field of params.excludeSourceFields ?? []) {
    searchParams.append("exclude_source_fields", field);
  }

  return searchParams.toString();
}

function escapeESReservedCharacters(value: string): string {
  return value.replace(/[+\-=!(){}[\]^"~*?:\\/|&]/g, "\\$&");
}

function wildcardValue(value = ""): string {
  return value ? `.*${escapeESReservedCharacters(value)}.*` : ".*";
}

function buildAggregateParams(params: SearchAggregateParams): string {
  const searchParams = new URLSearchParams();

  searchParams.set("index", getSearchIndexParam(params.index));
  searchParams.set("field", params.field);
  searchParams.set("value", wildcardValue(params.value));
  searchParams.set("deleted", String(params.deleted ?? false));
  appendJsonParam(searchParams, "q", params.query ?? "");

  if (params.sourceFields) {
    searchParams.set("sourceFields", params.sourceFields);
  }
  if (params.size !== undefined) {
    searchParams.set("size", String(params.size));
  }
  if (params.queryText) {
    searchParams.set("queryText", params.queryText);
  }

  return searchParams.toString();
}

function buildAggregateBody(params: SearchAggregateParams): SearchAggregateBody {
  return {
    fieldName: params.field,
    fieldValue: wildcardValue(params.value),
    index: getSearchIndexParam(params.index),
    query: params.query,
    size: params.size,
  };
}

export const search = {
  aggregate: async <TSource = MetadataAsset>(
    params: SearchAggregateParams,
    options: { signal?: AbortSignal } = {}
  ) => {
    const response = params.independent
      ? await request<SearchResponseLike<TSource>>(`${API_PREFIX}/search/aggregate`, {
          body: JSON.stringify(buildAggregateBody(params)),
          method: "POST",
          ...(options.signal ? { signal: options.signal } : {}),
        })
      : await request<SearchResponseLike<TSource>>(
          `${API_PREFIX}/search/aggregate?${buildAggregateParams(params)}`,
          options.signal ? { signal: options.signal } : {}
        );

    return normalizeAggregations(response);
  },
  query: async <TSource = MetadataAsset>(
    params: SearchQueryParams,
    options: { signal?: AbortSignal } = {}
  ): Promise<SearchResponse<TSource>> => {
    const response = await request<SearchResponse<TSource>>(
      `${API_PREFIX}/search/query?${buildQueryParams(params)}`,
      options.signal ? { signal: options.signal } : {}
    );

    return normalizeAggregations(response);
  },
};
