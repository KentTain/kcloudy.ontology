import { request } from "../metadata-client";
import type {
  AddLineageRequest,
  FkCandidatesResponse,
  FkConfirmPayload,
  FkConfirmResponse,
  LineageConfig,
  LineageData,
  LineageDirection,
  LineageExportResponse,
  LineagePagingInfo,
  LineagePlatformView,
  LineagePlatformViewParam,
} from "../schemas";

const API_PREFIX = "/api/v1";

function buildQuery(params: Record<string, unknown>): string {
  const query = new URLSearchParams();

  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "") {
      return;
    }
    query.set(key, typeof value === "string" ? value : String(value));
  });

  return query.toString();
}

function lineageConfigParams(config?: Partial<LineageConfig>) {
  return {
    downstreamDepth: config?.downstreamDepth ?? 1,
    size: config?.nodesPerLayer ?? 50,
    upstreamDepth: config?.upstreamDepth ?? 1,
  };
}

function getPlatformViewParam(view: LineagePlatformView): LineagePlatformViewParam {
  switch (view) {
    case "Domain":
      return "domain";
    case "DataProduct":
      return "dataProduct";
    case "None":
      return "service";
    default:
      return "service";
  }
}

export const lineage = {
  exportByEntityCountAsync: (params: {
    direction: LineageDirection;
    entityType?: string;
    fqn: string;
    from?: number;
    maxDepth?: number;
    nodeDepth: number;
    queryFilter?: string;
    size?: number;
    type?: string;
  }) =>
    request<LineageExportResponse>(
      `${API_PREFIX}/lineage/exportByEntityCountAsync?${buildQuery({
        ...params,
        entityType: params.entityType ?? params.type,
        maxDepth: params.maxDepth ?? params.nodeDepth,
        query_filter: params.queryFilter,
        queryFilter: undefined,
        type: undefined,
      })}`
    ),
  exportLineageAsync: (
    fqn: string,
    entityType?: string,
    config?: Partial<LineageConfig>,
    queryFilter?: string
  ) =>
    request<LineageExportResponse>(
      `${API_PREFIX}/lineage/exportAsync?${buildQuery({
        ...lineageConfigParams(config),
        fqn,
        includeDeleted: false,
        query_filter: queryFilter,
        type: entityType,
      })}`
    ),
  getDataQualityLineage: (fqn: string, config?: Partial<LineageConfig>, queryFilter?: string) =>
    request<LineageData>(
      `${API_PREFIX}/lineage/getDataQualityLineage?${buildQuery({
        fqn,
        includeDeleted: false,
        query_filter: queryFilter,
        upstreamDepth: config?.upstreamDepth ?? 1,
      })}`
    ),
  getFkCandidates: (service?: string) =>
    request<FkCandidatesResponse>(`${API_PREFIX}/lineage/fkCandidates?${buildQuery({ service })}`),
  confirmFkCandidates: (candidates: FkConfirmPayload[]) =>
    request<FkConfirmResponse>(`${API_PREFIX}/lineage/fkCandidates/confirm`, {
      body: JSON.stringify({ candidates }),
      method: "POST",
    }),
  removeFkEdges: (service?: string) =>
    request<{ removed: number }>(`${API_PREFIX}/lineage/fkCandidates?${buildQuery({ service })}`, {
      method: "DELETE",
    }),
  getLineage: (params: {
    columnFilter?: string;
    config?: Partial<LineageConfig>;
    direction?: LineageDirection;
    entityType: string;
    fqn: string;
    from?: number;
    queryFilter?: string;
  }) => {
    const path = params.direction
      ? `${API_PREFIX}/lineage/getLineage/${params.direction}`
      : `${API_PREFIX}/lineage/getLineage`;

    return request<LineageData>(
      `${path}?${buildQuery({
        ...lineageConfigParams(params.config),
        column_filter: params.columnFilter,
        fqn: params.fqn,
        from: params.from,
        includeDeleted: false,
        query_filter: params.queryFilter,
        type: params.entityType,
      })}`
    );
  },
  getLineageByEntityCount: (params: {
    columnFilter?: string;
    direction: LineageDirection;
    downstreamDepth?: number;
    entityType?: string;
    fqn: string;
    from: number;
    includePaginationInfo?: boolean;
    maxDepth?: number;
    nodeDepth: number;
    queryFilter?: string;
    size: number;
    type?: string;
    upstreamDepth?: number;
  }) =>
    request<{
      downstreamEdges?: LineageData["downstreamEdges"];
      nodes?: LineageData["nodes"];
      paginationInfo?: LineagePagingInfo;
      upstreamEdges?: LineageData["upstreamEdges"];
    }>(
      `${API_PREFIX}/lineage/getLineageByEntityCount?${buildQuery({
        ...params,
        columnFilter: undefined,
        column_filter: params.columnFilter,
        entityType: params.entityType ?? params.type,
        includePaginationInfo: undefined,
        include_pagination_info: params.includePaginationInfo,
        maxDepth: params.maxDepth ?? params.nodeDepth,
        query_filter: params.queryFilter,
        queryFilter: undefined,
        type: undefined,
      })}`
    ),
  getPagingInfo: (params: {
    downstreamDepth?: number;
    entityType?: string;
    fqn: string;
    queryFilter?: string;
    type?: string;
    upstreamDepth?: number;
  }) =>
    request<LineagePagingInfo>(
      `${API_PREFIX}/lineage/getPaginationInfo?${buildQuery({
        ...params,
        entityType: params.entityType ?? params.type,
        query_filter: params.queryFilter,
        type: undefined,
      })}`
    ),
  getPlatformLineage: (params: {
    config?: Partial<LineageConfig>;
    queryFilter?: string;
    view: LineagePlatformView;
  }) =>
    request<LineageData>(
      `${API_PREFIX}/lineage/getPlatformLineage?${buildQuery({
        ...lineageConfigParams(params.config),
        includeDeleted: false,
        query_filter: params.queryFilter,
        view: getPlatformViewParam(params.view),
      })}`
    ),
  updateLineageEdge: (edge: AddLineageRequest) =>
    request<AddLineageRequest>(`${API_PREFIX}/lineage`, {
      body: JSON.stringify(edge),
      method: "PUT",
    }),
  deleteLineageEdge: (params: { fromId: string; fromType: string; toId: string; toType: string }) =>
    request<{ deleted: boolean }>(
      `${API_PREFIX}/lineage/${encodeURIComponent(params.fromType)}/${encodeURIComponent(params.fromId)}/${encodeURIComponent(params.toType)}/${encodeURIComponent(params.toId)}`,
      { method: "DELETE" }
    ),
};
