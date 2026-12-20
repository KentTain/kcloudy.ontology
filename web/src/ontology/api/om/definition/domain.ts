import { request } from "../metadata-client";
import type {
  CreateDomain,
  Domain,
  DomainAssetsPayload,
  DomainDeleteOptions,
  DomainDetailParams,
  DomainHierarchyParams,
  DomainListParams,
  DomainListResult,
  DomainPagingResponse,
  DomainPatchOperation,
  DomainSearchQueryFilter,
  DomainSearchResponse,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 10;
const DOMAIN_SEARCH_INDEX = "domain";
const DOMAIN_DETAIL_FIELDS = [
  "owners",
  "experts",
  "tags",
  "followers",
  "children",
  "parent",
  "extension",
  "domainType",
];
const DOMAIN_HIERARCHY_FIELDS = [
  "owners",
  "experts",
  "tags",
  "children",
  "parent",
  "extension",
  "domainType",
];

const TOP_LEVEL_DOMAIN_FILTER: DomainSearchQueryFilter = {
  query: {
    bool: {
      must: [],
      must_not: [
        {
          exists: {
            field: "parent",
          },
        },
      ],
    },
  },
};

function buildDomainSearchQuery(params: DomainListParams): string {
  const page = params.page ?? 1;
  const size = params.size ?? DEFAULT_PAGE_SIZE;
  const searchParams = new URLSearchParams();

  searchParams.set("q", params.query ?? "");
  searchParams.set("index", DOMAIN_SEARCH_INDEX);
  searchParams.set("from", String((page - 1) * size));
  searchParams.set("size", String(size));
  searchParams.set("deleted", String(params.deleted ?? false));
  searchParams.set("query_filter", JSON.stringify(params.queryFilter ?? TOP_LEVEL_DOMAIN_FILTER));
  searchParams.set("track_total_hits", "true");

  return searchParams.toString();
}

function appendArrayParam(params: URLSearchParams, key: string, value?: string | string[]) {
  if (!value) {
    return;
  }
  params.set(key, Array.isArray(value) ? value.join(",") : value);
}

function buildQuery(params: Record<string, unknown>) {
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (
      value === undefined ||
      value === null ||
      value === "" ||
      (Array.isArray(value) && value.length === 0)
    ) {
      continue;
    }
    searchParams.set(key, Array.isArray(value) ? value.join(",") : String(value));
  }
  return searchParams.toString();
}

function buildDomainDetailQuery(params: DomainDetailParams = {}) {
  const searchParams = new URLSearchParams();
  appendArrayParam(searchParams, "fields", params.fields ?? DOMAIN_DETAIL_FIELDS);
  return searchParams.toString();
}

function buildDomainHierarchyQuery(params: DomainHierarchyParams = {}) {
  const limit = params.limit ?? DEFAULT_PAGE_SIZE;
  const page = params.page ?? 1;
  const searchParams = new URLSearchParams();

  appendArrayParam(searchParams, "fields", params.fields ?? DOMAIN_HIERARCHY_FIELDS);
  searchParams.set("limit", String(limit));
  if (params.page !== undefined && !params.after && !params.before) {
    searchParams.set("offset", String((page - 1) * limit));
  }
  if (params.after) {
    searchParams.set("after", params.after);
  }
  if (params.before) {
    searchParams.set("before", params.before);
  }
  if (params.directChildrenOf) {
    searchParams.set("directChildrenOf", params.directChildrenOf);
  }
  if (params.query) {
    searchParams.set("q", params.query);
  }
  if (params.deleted !== undefined) {
    searchParams.set("deleted", String(params.deleted));
  }

  return searchParams.toString();
}

function buildDeleteQuery(options: DomainDeleteOptions = {}): string {
  const searchParams = new URLSearchParams();

  searchParams.set("recursive", String(options.recursive ?? false));
  searchParams.set("hardDelete", String(options.hardDelete ?? true));

  return searchParams.toString();
}

function encodeFqn(fqn: string) {
  return encodeURIComponent(fqn);
}

function normalizeDomainHit(hit: DomainSearchResponse["hits"]["hits"][number]) {
  return {
    ...hit._source,
    id: hit._source.id ?? hit._id,
  };
}

function normalizeDomainPagingResponse(
  response: DomainPagingResponse | Domain[],
  page: number,
  pageSize: number
): DomainListResult {
  if (Array.isArray(response)) {
    return {
      items: response,
      page,
      size: pageSize,
      total: response.length,
    };
  }

  const items = response.data ?? response.items ?? [];
  return {
    items,
    page,
    paging: response.paging,
    size: pageSize,
    total: response.paging?.total ?? response.total ?? items.length,
  };
}

export const domain = {
  addAssetsToDomain: (fqn: string, payload: DomainAssetsPayload) =>
    request<Domain>(`${API_PREFIX}/domains/name/${encodeFqn(fqn)}/assets/add`, {
      body: JSON.stringify(payload),
      method: "PUT",
    }),
  createDomain: (payload: CreateDomain) =>
    request<Domain>(`${API_PREFIX}/domains`, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  deleteDomain: (id: string, options?: DomainDeleteOptions) =>
    request<undefined | Domain>(
      `${API_PREFIX}/domains/${encodeURIComponent(id)}?${buildDeleteQuery(options)}`,
      {
        method: "DELETE",
      }
    ),
  deleteDomains: async (ids: string[], options?: DomainDeleteOptions) => {
    for (const id of ids) {
      await domain.deleteDomain(id, options);
    }
  },
  getDomainByName: (name: string, params?: DomainDetailParams) =>
    request<Domain>(
      `${API_PREFIX}/domains/name/${encodeFqn(name)}?${buildDomainDetailQuery(params)}`,
      { signal: params?.signal }
    ),
  listDomainHierarchy: async (params: DomainHierarchyParams = {}) => {
    const page = params.page ?? 1;
    const pageSize = params.limit ?? DEFAULT_PAGE_SIZE;
    const response = await request<DomainPagingResponse | Domain[]>(
      `${API_PREFIX}/domains/hierarchy?${buildDomainHierarchyQuery(params)}`,
      {
        signal: params.signal,
      }
    );
    return normalizeDomainPagingResponse(response, page, pageSize);
  },
  listDomains: async ({
    deleted,
    page = 1,
    query = "",
    queryFilter,
    signal,
    size = DEFAULT_PAGE_SIZE,
  }: DomainListParams): Promise<DomainListResult> => {
    const response = await request<DomainSearchResponse>(
      `${API_PREFIX}/search/query?${buildDomainSearchQuery({
        deleted,
        page,
        query,
        queryFilter,
        size,
      })}`,
      { signal }
    );

    return {
      items: response.hits.hits.map(normalizeDomainHit),
      page,
      size,
      total: response.hits.total.value,
    };
  },
  patchDomain: (id: string, patch: DomainPatchOperation[]) =>
    request<Domain>(`${API_PREFIX}/domains/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
  removeAssetsFromDomain: (fqn: string, payload: DomainAssetsPayload) =>
    request<Domain>(`${API_PREFIX}/domains/name/${encodeFqn(fqn)}/assets/remove`, {
      body: JSON.stringify(payload),
      method: "PUT",
    }),
  searchDomains: async ({
    deleted,
    page = 1,
    query = "",
    queryFilter,
    signal,
    size = DEFAULT_PAGE_SIZE,
  }: DomainListParams): Promise<DomainListResult> => {
    const response = await request<DomainSearchResponse>(
      `${API_PREFIX}/search/query?${buildQuery({
        deleted: deleted ?? false,
        from: (page - 1) * size,
        index: DOMAIN_SEARCH_INDEX,
        q: query,
        query_filter: queryFilter ? JSON.stringify(queryFilter) : undefined,
        size,
        track_total_hits: true,
      })}`,
      { signal }
    );

    return {
      aggregations: response.aggregations,
      items: response.hits.hits.map(normalizeDomainHit),
      page,
      size,
      total: response.hits.total.value,
    };
  },
};
