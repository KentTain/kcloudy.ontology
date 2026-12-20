import { request } from "../metadata-client";
import type {
  ApiCollectionEntity,
  ApiCollectionListResponse,
  CreateIngestionPipelinePayload,
  CreateServicePayload,
  CreateTestConnectionWorkflowPayload,
  DatabaseListResponse,
  IncludeDeletedMode,
  IngestionPipelineEntity,
  IngestionPipelineListResponse,
  OpenMetadataCsvExportResponse,
  PipelineRunHistoryResponse,
  PipelineServiceStatus,
  PipelineStatus,
  PipelineType,
  ServiceCategory,
  ServiceEntity,
  ServiceListResponse,
  ServicePatchPayload,
  SettingsSearchResponse,
  TestConnectionDefinition,
  TestConnectionWorkflow,
} from "../schemas";

const API_PREFIX = "/api/v1";
const OWNER_FIELDS = "owners";

function appendDefinedParams(searchParams: URLSearchParams, params: Record<string, unknown>) {
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    searchParams.set(key, String(value));
  }
}

function withQuery(path: string, params: Record<string, unknown>) {
  const searchParams = new URLSearchParams();
  appendDefinedParams(searchParams, params);
  const query = searchParams.toString();

  return query ? `${path}?${query}` : path;
}

function encodeFqn(fqn: string) {
  return encodeURIComponent(fqn);
}

function patchInit(body: ServicePatchPayload): RequestInit {
  return {
    body: JSON.stringify(body),
    headers: {
      "Content-Type": "application/json-patch+json",
    },
    method: "PATCH",
  };
}

export interface ListServicesParams {
  after?: string;
  before?: string;
  fields?: string;
  include?: IncludeDeletedMode;
  limit?: number;
  serviceCategory: ServiceCategory;
  signal?: AbortSignal;
}

export interface SearchServicesParams {
  deleted?: boolean;
  from?: number;
  limit?: number;
  query?: string;
  queryFilter?: Record<string, unknown>;
  searchIndex: string;
  signal?: AbortSignal;
}

export interface SearchSettingsEntitiesParams {
  deleted?: boolean;
  from?: number;
  limit?: number;
  query?: string;
  queryFilter?: Record<string, unknown>;
  searchIndex: string;
  signal?: AbortSignal;
  trackTotalHits?: boolean;
}

export interface ListDatabasesParams {
  after?: string;
  before?: string;
  fields?: string;
  include?: IncludeDeletedMode;
  limit?: number;
  service: string;
  signal?: AbortSignal;
}

export interface ListApiCollectionsParams {
  after?: string;
  before?: string;
  fields?: string;
  include?: IncludeDeletedMode;
  limit?: number;
  service: string;
  signal?: AbortSignal;
}

export interface ListIngestionPipelinesParams {
  after?: string;
  before?: string;
  fields?: string;
  limit?: number;
  pipelineType?: PipelineType[] | string[];
  service?: string;
  /** T5 采集任务聚合列表跨服务直 list：不传即全量 */
  serviceType?: string;
  signal?: AbortSignal;
  testSuite?: string;
}

export const settingsServices = {
  /** 批7 F4：同步连通测试（后端 GET /{collection}/name/{fqn}/test，结果落 payload） */
  testServiceConnection: (serviceCategory: string, fqn: string, signal?: AbortSignal) =>
    request(
      `${API_PREFIX}/services/${encodeURIComponent(serviceCategory)}/name/${encodeURIComponent(fqn)}/test`,
      {
        signal,
      }
    ),

  /** 服务连接执行凭证状态（读面 botPat 已剥除，仅返回是否已配置） */
  getServiceCredentialStatus: (serviceCategory: string, fqn: string) =>
    request<{ hasBotPat: boolean }>(
      `${API_PREFIX}/services/${encodeURIComponent(serviceCategory)}/name/${encodeURIComponent(fqn)}/credentialStatus`
    ),

  /** 保存前直测（后端 POST /{collection}/testConnection，OM TestServiceConnectionRequest 语义，不落库） */
  testServiceConnectionByRequest: (
    serviceCategory: string,
    requestPayload: Record<string, unknown>,
    signal?: AbortSignal
  ) =>
    request(`${API_PREFIX}/services/${encodeURIComponent(serviceCategory)}/testConnection`, {
      body: JSON.stringify(requestPayload),
      method: "POST",
      signal,
    }),

  createIngestionPipeline: (payload: CreateIngestionPipelinePayload) =>
    request<IngestionPipelineEntity>(`${API_PREFIX}/services/ingestionPipelines`, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  createService: (serviceCategory: ServiceCategory, payload: CreateServicePayload) =>
    request<ServiceEntity>(`${API_PREFIX}/services/${serviceCategory}`, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  deleteIngestionPipeline: (id: string) =>
    request<void>(
      `${API_PREFIX}/services/ingestionPipelines/${encodeURIComponent(id)}?hardDelete=true`,
      { method: "DELETE" }
    ),
  deleteService: (
    serviceCategory: ServiceCategory,
    id: string,
    params: { hardDelete?: boolean; recursive?: boolean } = {}
  ) =>
    request<void>(
      withQuery(`${API_PREFIX}/services/${serviceCategory}/${encodeURIComponent(id)}`, {
        hardDelete: params.hardDelete ?? false,
        recursive: params.recursive ?? true,
      }),
      { method: "DELETE" }
    ),
  deployIngestionPipeline: (id: string) =>
    request<IngestionPipelineEntity>(
      `${API_PREFIX}/services/ingestionPipelines/deploy/${encodeURIComponent(id)}`,
      { method: "POST" }
    ),
  exportDatabaseServiceDetailsInCsv: (fqn: string, params: { recursive?: boolean } = {}) =>
    request<string | OpenMetadataCsvExportResponse | undefined>(
      withQuery(`${API_PREFIX}/services/databaseServices/name/${encodeFqn(fqn)}/exportAsync`, {
        recursive: params.recursive ?? true,
      })
    ),
  createWorkflow: (payload: CreateTestConnectionWorkflowPayload, signal?: AbortSignal) =>
    request<TestConnectionWorkflow>(`${API_PREFIX}/automations/workflows`, {
      body: JSON.stringify(payload),
      method: "POST",
      signal,
    }),
  deleteWorkflow: (id: string, hardDelete = true) =>
    request<TestConnectionWorkflow>(
      withQuery(`${API_PREFIX}/automations/workflows/${encodeURIComponent(id)}`, {
        hardDelete,
      }),
      { method: "DELETE" }
    ),
  getAirflowStatus: (signal?: AbortSignal) =>
    request<PipelineServiceStatus>(`${API_PREFIX}/services/ingestionPipelines/status`, { signal }),
  getPipelineRunHistory: (
    fqn: string,
    params: {
      endTs?: number;
      limit?: number;
      signal?: AbortSignal;
      startTs?: number;
    } = {}
  ) =>
    request<PipelineRunHistoryResponse>(
      withQuery(`${API_PREFIX}/services/ingestionPipelines/${encodeFqn(fqn)}/pipelineStatus`, {
        endTs: params.endTs,
        limit: params.limit,
        startTs: params.startTs,
      }),
      { signal: params.signal }
    ).then((response) => {
      // 后端 run 条目为 OM 1.x 形态（状态嵌在 executionStatus 数组），前端契约是
      // OM 2.x 扁平 pipelineState——在此归一，避免状态列恒回退「待处理」
      const data = (response.data ?? []).map((run) => {
        const entries = (
          run as PipelineStatus & {
            executionStatus?: Array<{
              endDate?: number;
              executionStatus?: string;
              startDate?: number;
            }>;
          }
        ).executionStatus;
        const last = entries?.at(-1);
        return last
          ? {
              ...run,
              endDate: run.endDate ?? last.endDate,
              pipelineState: run.pipelineState ?? last.executionStatus,
              startDate: run.startDate ?? last.startDate,
            }
          : run;
      });
      return { ...response, data };
    }),
  getPipelineServiceHostIp: () =>
    request<{ ip?: string }>(`${API_PREFIX}/services/ingestionPipelines/ip`),
  getIngestionPipelineByFqn: (
    fqn: string,
    params: { fields?: string; signal?: AbortSignal } = {}
  ) =>
    request<IngestionPipelineEntity>(
      withQuery(`${API_PREFIX}/services/ingestionPipelines/name/${encodeFqn(fqn)}`, {
        fields: params.fields,
      }),
      {
        signal: params.signal,
      }
    ),
  getServiceByFqn: (
    serviceCategory: ServiceCategory,
    fqn: string,
    params: {
      fields?: string;
      include?: IncludeDeletedMode;
      includeRelations?: string;
    } = {}
  ) =>
    request<ServiceEntity>(
      withQuery(`${API_PREFIX}/services/${serviceCategory}/name/${encodeFqn(fqn)}`, {
        fields: params.fields,
        include: params.include ?? "non-deleted",
        includeRelations: params.includeRelations ?? "owners:non-deleted,experts:non-deleted",
      })
    ),
  getTestConnectionDefinitionByName: (testDefinitionName: string, signal?: AbortSignal) =>
    request<TestConnectionDefinition>(
      `${API_PREFIX}/services/testConnectionDefinitions/name/${encodeFqn(testDefinitionName)}`,
      { signal }
    ),
  getWorkflowById: (id: string, signal?: AbortSignal) =>
    request<TestConnectionWorkflow>(
      `${API_PREFIX}/automations/workflows/${encodeURIComponent(id)}`,
      { signal }
    ),
  killIngestionPipeline: (id: string) =>
    request<IngestionPipelineEntity>(
      `${API_PREFIX}/services/ingestionPipelines/kill/${encodeURIComponent(id)}`,
      { method: "POST" }
    ),
  listDatabases: (params: ListDatabasesParams) =>
    request<DatabaseListResponse>(
      withQuery(`${API_PREFIX}/databases`, {
        after: params.after,
        before: params.before,
        fields: params.fields ?? "owners,tags,followers,domains,dataProducts,usageSummary",
        include: params.include ?? "non-deleted",
        limit: params.limit,
        service: params.service,
      }),
      { signal: params.signal }
    ),
  listApiCollections: (params: ListApiCollectionsParams) =>
    request<ApiCollectionListResponse>(
      withQuery(`${API_PREFIX}/apiCollections`, {
        after: params.after,
        before: params.before,
        fields: params.fields ?? "owners,tags,domains,dataProducts,certification,apiEndpoints",
        include: params.include ?? "non-deleted",
        limit: params.limit,
        service: params.service,
      }),
      { signal: params.signal }
    ),
  getApiCollectionByFqn: (
    fqn: string,
    params: {
      fields?: string;
      include?: IncludeDeletedMode;
      includeRelations?: string;
    } = {}
  ) =>
    request<ApiCollectionEntity>(
      withQuery(`${API_PREFIX}/apiCollections/name/${encodeFqn(fqn)}`, {
        fields: params.fields,
        include: params.include ?? "all",
        includeRelations: params.includeRelations ?? "owners:non-deleted,experts:non-deleted",
      })
    ),
  listIngestionPipelines: (params: ListIngestionPipelinesParams) =>
    request<IngestionPipelineListResponse>(
      withQuery(`${API_PREFIX}/services/ingestionPipelines`, {
        after: params.after,
        before: params.before,
        fields: params.fields ?? OWNER_FIELDS,
        limit: params.limit,
        pipelineType: params.pipelineType?.length ? params.pipelineType.join(",") : undefined,
        service: params.service,
        serviceType: params.serviceType,
        testSuite: params.testSuite,
      }),
      { signal: params.signal }
    ),
  listServices: (params: ListServicesParams) =>
    request<ServiceListResponse>(
      withQuery(`${API_PREFIX}/services/${params.serviceCategory}`, {
        after: params.after,
        before: params.before,
        fields: OWNER_FIELDS,
        include: params.include ?? "non-deleted",
        limit: params.limit,
      }),
      { signal: params.signal }
    ),
  patchService: (serviceCategory: ServiceCategory, id: string, payload: ServicePatchPayload) =>
    request<ServiceEntity>(
      `${API_PREFIX}/services/${serviceCategory}/${encodeURIComponent(id)}`,
      patchInit(payload)
    ),
  updateIngestionPipeline: (id: string, payload: ServicePatchPayload) =>
    request<IngestionPipelineEntity>(
      `${API_PREFIX}/services/ingestionPipelines/${encodeURIComponent(id)}`,
      patchInit(payload)
    ),
  restoreService: (serviceCategory: ServiceCategory, id: string) =>
    request<ServiceEntity>(`${API_PREFIX}/services/${serviceCategory}/restore`, {
      body: JSON.stringify({ id }),
      method: "PUT",
    }),
  searchServices: (params: SearchServicesParams) =>
    request<SettingsSearchResponse<ServiceEntity>>(
      withQuery(`${API_PREFIX}/search/query`, {
        deleted: params.deleted ?? false,
        from: params.from ?? 0,
        index: params.searchIndex,
        q: params.query ?? "*",
        query_filter: params.queryFilter ? JSON.stringify(params.queryFilter) : undefined,
        size: params.limit,
      }),
      { signal: params.signal }
    ),
  searchSettingsEntities: <T>(params: SearchSettingsEntitiesParams) =>
    request<SettingsSearchResponse<T>>(
      withQuery(`${API_PREFIX}/search/query`, {
        deleted: params.deleted ?? false,
        from: params.from ?? 0,
        index: params.searchIndex,
        q: params.query ?? "*",
        query_filter: params.queryFilter ? JSON.stringify(params.queryFilter) : undefined,
        size: params.limit,
        track_total_hits: params.trackTotalHits,
      }),
      { signal: params.signal }
    ),
  toggleIngestionPipeline: (id: string) =>
    request<IngestionPipelineEntity>(
      `${API_PREFIX}/services/ingestionPipelines/toggleIngestion/${encodeURIComponent(id)}`,
      { method: "POST" }
    ),
  triggerWorkflow: (id: string, signal?: AbortSignal) =>
    request<void>(`${API_PREFIX}/automations/workflows/trigger/${encodeURIComponent(id)}`, {
      method: "POST",
      signal,
    }),
  triggerIngestionPipeline: (id: string) =>
    request<IngestionPipelineEntity>(
      `${API_PREFIX}/services/ingestionPipelines/trigger/${encodeURIComponent(id)}`,
      { method: "POST" }
    ),
};
