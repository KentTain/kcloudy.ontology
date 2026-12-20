/**
 * 探索检索 API（OM /search/query 契约）
 */

import { apiClient } from "@/framework/api/client";

/** 检索命中 */
export interface SearchHit {
  entityType: string;
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string | null;
  description?: string | null;
}

/** 分面计数 */
export interface SearchFacets {
  entityType: { name: string; count: number }[];
  tag: { name: string; count: number }[];
}

export interface SearchResponse {
  data: SearchHit[];
  paging?: { before?: string; after?: string };
  facets: SearchFacets;
  total?: number;
}

/** 可检索实体类型（与后端 _SEARCHABLE_SPECS 对齐；glossaryTerm E2E 2026-09-30 补齐） */
export const SEARCHABLE_TYPES: { id: string; name: string }[] = [
  { id: "glossaryTerm", name: "业务术语" },
  { id: "database", name: "数据库" },
  { id: "databaseSchema", name: "Schema" },
  { id: "table", name: "数据表" },
  { id: "dashboard", name: "看板" },
  { id: "apiCollection", name: "API 集合" },
  { id: "apiEndpoint", name: "API 端点" },
  { id: "topic", name: "主题" },
  { id: "pipeline", name: "数据采集任务" },
  { id: "mlmodel", name: "机器学习模型" },
  { id: "container", name: "存储容器" },
  { id: "storedProcedure", name: "存储过程" },
  { id: "query", name: "查询" },
  { id: "dashboardDataModel", name: "看板数据模型" },
  { id: "searchIndex", name: "搜索索引" },
  { id: "chart", name: "图表" },
  { id: "databaseService", name: "数据源" },
  { id: "dashboardService", name: "看板服务" },
  { id: "apiService", name: "API 服务" },
  { id: "messagingService", name: "消息服务" },
  { id: "pipelineService", name: "采集任务服务" },
  { id: "storageService", name: "存储服务" },
  { id: "mlmodelService", name: "机器学习服务" },
];

/** 高级筛选条件（结构化 queryFilter 子集，C10 余项 B2） */
export interface FilterCondition {
  field: string;
  operator: "contains" | "eq" | "neq" | "in" | "exists";
  value: string | string[] | boolean;
}

export interface SearchParams {
  q?: string;
  entityType?: string;
  tag?: string;
  must?: FilterCondition[];
  mustNot?: FilterCondition[];
  limit?: number;
  offset?: number;
}

export async function searchQuery(params: SearchParams): Promise<SearchResponse> {
  const queryFilter: Record<string, unknown> = {};
  if (params.entityType) queryFilter.entityType = params.entityType;
  if (params.tag) queryFilter.tag = params.tag;
  if (params.must?.length) queryFilter.must = params.must;
  if (params.mustNot?.length) queryFilter.mustNot = params.mustNot;
  const response = await apiClient.post<SearchResponse, SearchResponse>(
    "/ontology/api/v1/search/query",
    {
      q: params.q || "",
      queryFilter: Object.keys(queryFilter).length ? queryFilter : undefined,
      limit: params.limit ?? 10,
      offset: params.offset ?? 0,
    }
  );
  // body 即 {data, paging, facets}（拦截器已解包一层，整体返回）
  return response;
}
