import { request } from "../metadata-client";
import type {
  CreateDataProduct,
  DataProduct,
  DataProductDeleteOptions,
  DataProductDetailParams,
  DataProductListParams,
  DataProductListResult,
  DataProductPatchOperation,
  DataProductPort,
  DataProductPortsResponse,
  DataProductPortsViewResponse,
  DataProductRelationPayload,
  DataProductSearchResponse,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 10;
const DATA_PRODUCT_SEARCH_INDEX = "dataProduct";
const DATA_PRODUCT_DETAIL_FIELDS = [
  "domains",
  "owners",
  "experts",
  "assets",
  "extension",
  "tags",
  "followers",
  "reviewers",
  "votes",
  "certification",
];
const DATA_PRODUCT_PORT_FIELDS = "owners,tags,domains,extension";

function appendArrayParam(searchParams: URLSearchParams, key: string, value?: string | string[]) {
  if (value === undefined || value === "") {
    return;
  }
  searchParams.set(key, Array.isArray(value) ? value.join(",") : value);
}

function withQuery(path: string, params: Record<string, unknown>) {
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    if (key === "fields" && Array.isArray(value)) {
      appendArrayParam(searchParams, key, value as string[]);
      continue;
    }
    searchParams.set(key, String(value));
  }
  const query = searchParams.toString();
  return query ? `${path}?${query}` : path;
}

function buildDataProductSearchQuery(params: DataProductListParams): string {
  const page = params.page ?? 1;
  const size = params.size ?? DEFAULT_PAGE_SIZE;
  const searchParams = new URLSearchParams();

  searchParams.set("q", params.query ?? "");
  searchParams.set("index", DATA_PRODUCT_SEARCH_INDEX);
  searchParams.set("from", String((page - 1) * size));
  searchParams.set("size", String(size));
  searchParams.set("deleted", String(params.deleted ?? false));
  searchParams.set("track_total_hits", "true");
  if (params.queryFilter) {
    searchParams.set("query_filter", JSON.stringify(params.queryFilter));
  }

  return searchParams.toString();
}

function buildDeleteQuery(options: DataProductDeleteOptions = {}): string {
  const searchParams = new URLSearchParams();

  searchParams.set("recursive", String(options.recursive ?? false));
  searchParams.set("hardDelete", String(options.hardDelete ?? true));

  return searchParams.toString();
}

/** 端口视图并调请求：拉单方向端口并归一成分页形态 */
async function portsViewRequest(
  url: string,
  signal?: AbortSignal
): Promise<DataProductPortsResponse> {
  const response = await request<DataProductPortsResponse | DataProductPort[]>(
    url,
    signal ? { signal } : {}
  );
  return normalizePortsResponse(response);
}

function normalizePortsResponse(
  response: DataProductPortsResponse | DataProductPort[]
): DataProductPortsResponse {
  if (Array.isArray(response)) {
    return {
      data: response,
      paging: {
        total: response.length,
      },
    };
  }

  return {
    data: response.data ?? [],
    paging: response.paging ?? {
      total: response.data?.length ?? 0,
    },
  };
}

function normalizeDataProductHit(
  hit: DataProductSearchResponse["hits"]["hits"][number]
): DataProduct {
  return {
    ...hit._source,
    id: hit._source.id ?? hit._id,
  };
}

export const dataProduct = {
  createDataProduct: (payload: CreateDataProduct) =>
    request<DataProduct>(`${API_PREFIX}/dataProducts`, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  deleteDataProduct: (id: string, options?: DataProductDeleteOptions) =>
    request<undefined | DataProduct>(
      `${API_PREFIX}/dataProducts/${encodeURIComponent(id)}?${buildDeleteQuery(options)}`,
      {
        method: "DELETE",
      }
    ),
  deleteDataProducts: async (ids: string[], options?: DataProductDeleteOptions) => {
    for (const id of ids) {
      await dataProduct.deleteDataProduct(id, options);
    }
  },
  getDataProductByFqn: (fqn: string, params: DataProductDetailParams = {}) =>
    request<DataProduct>(
      withQuery(`${API_PREFIX}/dataProducts/name/${encodeURIComponent(fqn)}`, {
        fields: params.fields ?? DATA_PRODUCT_DETAIL_FIELDS,
        include: params.include ?? "all",
        includeRelations: params.includeRelations ?? "owners:non-deleted,experts:non-deleted",
      }),
      { signal: params.signal }
    ),
  addAssetsToDataProduct: (fqn: string, assets: DataProductRelationPayload) =>
    request<DataProduct>(`${API_PREFIX}/dataProducts/${encodeURIComponent(fqn)}/assets/add`, {
      body: JSON.stringify(assets),
      method: "PUT",
    }),
  removeAssetsFromDataProduct: (fqn: string, assets: DataProductRelationPayload) =>
    request<DataProduct>(`${API_PREFIX}/dataProducts/${encodeURIComponent(fqn)}/assets/remove`, {
      body: JSON.stringify(assets),
      method: "PUT",
    }),
  /** 端口视图 = inputPorts + outputPorts 并调聚合（后端无 portsView 聚合端点） */
  getDataProductPortsView: async (
    fqn: string,
    params: {
      fields?: string | string[];
      inputLimit?: number;
      inputOffset?: number;
      outputLimit?: number;
      outputOffset?: number;
      signal?: AbortSignal;
    } = {}
  ): Promise<DataProductPortsViewResponse> => {
    const fields = params.fields ?? DATA_PRODUCT_PORT_FIELDS;
    const [inputPorts, outputPorts] = await Promise.all([
      portsViewRequest(
        withQuery(`${API_PREFIX}/dataProducts/name/${encodeURIComponent(fqn)}/inputPorts`, {
          fields,
          limit: params.inputLimit,
          offset: params.inputOffset,
        }),
        params.signal
      ),
      portsViewRequest(
        withQuery(`${API_PREFIX}/dataProducts/name/${encodeURIComponent(fqn)}/outputPorts`, {
          fields,
          limit: params.outputLimit,
          offset: params.outputOffset,
        }),
        params.signal
      ),
    ]);
    return { inputPorts, outputPorts };
  },
  getDataProductInputPorts: async (
    fqn: string,
    params: {
      fields?: string | string[];
      limit?: number;
      offset?: number;
      signal?: AbortSignal;
    } = {}
  ) => {
    const response = await request<DataProductPortsResponse | DataProductPort[]>(
      withQuery(`${API_PREFIX}/dataProducts/name/${encodeURIComponent(fqn)}/inputPorts`, {
        fields: params.fields ?? DATA_PRODUCT_PORT_FIELDS,
        limit: params.limit,
        offset: params.offset,
      }),
      { signal: params.signal }
    );
    return normalizePortsResponse(response);
  },
  getDataProductOutputPorts: async (
    fqn: string,
    params: {
      fields?: string | string[];
      limit?: number;
      offset?: number;
      signal?: AbortSignal;
    } = {}
  ) => {
    const response = await request<DataProductPortsResponse | DataProductPort[]>(
      withQuery(`${API_PREFIX}/dataProducts/name/${encodeURIComponent(fqn)}/outputPorts`, {
        fields: params.fields ?? DATA_PRODUCT_PORT_FIELDS,
        limit: params.limit,
        offset: params.offset,
      }),
      { signal: params.signal }
    );
    return normalizePortsResponse(response);
  },
  addInputPortsToDataProduct: (fqn: string, ports: DataProductRelationPayload) =>
    request<DataProduct>(`${API_PREFIX}/dataProducts/${encodeURIComponent(fqn)}/inputPorts/add`, {
      body: JSON.stringify(ports),
      method: "PUT",
    }),
  removeInputPortsFromDataProduct: (fqn: string, ports: DataProductRelationPayload) =>
    request<DataProduct>(
      `${API_PREFIX}/dataProducts/${encodeURIComponent(fqn)}/inputPorts/remove`,
      {
        body: JSON.stringify(ports),
        method: "PUT",
      }
    ),
  addOutputPortsToDataProduct: (fqn: string, ports: DataProductRelationPayload) =>
    request<DataProduct>(`${API_PREFIX}/dataProducts/${encodeURIComponent(fqn)}/outputPorts/add`, {
      body: JSON.stringify(ports),
      method: "PUT",
    }),
  removeOutputPortsFromDataProduct: (fqn: string, ports: DataProductRelationPayload) =>
    request<DataProduct>(
      `${API_PREFIX}/dataProducts/${encodeURIComponent(fqn)}/outputPorts/remove`,
      {
        body: JSON.stringify(ports),
        method: "PUT",
      }
    ),
  listDataProducts: async ({
    deleted,
    page = 1,
    queryFilter,
    query = "",
    signal,
    size = DEFAULT_PAGE_SIZE,
  }: DataProductListParams): Promise<DataProductListResult> => {
    const response = await request<DataProductSearchResponse>(
      `${API_PREFIX}/search/query?${buildDataProductSearchQuery({
        deleted,
        page,
        query,
        queryFilter,
        size,
      })}`,
      { signal }
    );

    return {
      aggregations: response.aggregations,
      items: response.hits.hits.map(normalizeDataProductHit),
      page,
      size,
      total: response.hits.total.value,
    };
  },
  listDataProductsByDomain: async (params: DataProductListParams) =>
    dataProduct.listDataProducts(params),
  patchDataProduct: (id: string, patch: DataProductPatchOperation[]) =>
    request<DataProduct>(`${API_PREFIX}/dataProducts/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
};
