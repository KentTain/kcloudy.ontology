import { ApiError, request } from "../metadata-client";
import type {
  CreateGlossary,
  CreateGlossaryTerm,
  CreateGlossaryTermRelation,
  EntityReference,
  FeedCountResponse,
  FeedListResponse,
  Glossary,
  GlossaryActivityParams,
  GlossaryDetailParams,
  GlossaryListParams,
  GlossaryPagingResponse,
  GlossaryPatchOperation,
  GlossaryTableResult,
  GlossaryTerm,
  GlossaryTermAssetsPayload,
  GlossaryTermAssetsResponse,
  GlossaryTermListParams,
  GlossaryTermRelationEdge,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 10;
const GLOSSARY_FIELDS = [
  "owners",
  "tags",
  "reviewers",
  "votes",
  "domains",
  "mutuallyExclusive",
  "termCount",
];
const GLOSSARY_DETAIL_FIELDS = [
  "owners",
  "tags",
  "reviewers",
  "domains",
  "mutuallyExclusive",
  "usageCount",
  "termCount",
];
export const GLOSSARY_TERM_DETAIL_FIELDS = [
  "owners",
  "reviewers",
  "tags",
  "domains",
  "relatedTerms",
  "references",
  "synonyms",
  "parent",
  "glossary",
  "children",
  "childrenCount",
  "extension",
  "mutuallyExclusive",
  "entityStatus",
  "usageCount",
  "updatedBy",
  "version",
  "style",
];
const TERM_FIELDS = [
  "childrenCount",
  "owners",
  "reviewers",
  "tags",
  "usageCount",
  "domains",
  "extension",
  "relatedTerms",
  "references",
  "synonyms",
];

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

function buildGlossaryListQuery(params: GlossaryListParams = {}) {
  const searchParams = new URLSearchParams();
  appendArrayParam(searchParams, "fields", params.fields ?? GLOSSARY_FIELDS);
  searchParams.set("limit", String(params.limit ?? 1000));
  if (params.after) {
    searchParams.set("after", params.after);
  }
  return searchParams.toString();
}

function buildGlossaryDetailQuery(params: GlossaryDetailParams = {}) {
  const searchParams = new URLSearchParams();
  appendArrayParam(searchParams, "fields", params.fields ?? GLOSSARY_DETAIL_FIELDS);
  return searchParams.toString();
}

function buildTermListQuery(params: GlossaryTermListParams = {}) {
  const limit = params.limit ?? DEFAULT_PAGE_SIZE;
  const page = params.page ?? 1;
  const searchParams = new URLSearchParams();

  appendArrayParam(searchParams, "fields", params.fields ?? TERM_FIELDS);
  searchParams.set("limit", String(limit));
  if (params.offset !== undefined) {
    searchParams.set("offset", String(params.offset));
  } else if (params.page !== undefined && !params.after && !params.before) {
    searchParams.set("offset", String((page - 1) * limit));
  }

  if (params.directChildrenOf) {
    searchParams.set("directChildrenOf", params.directChildrenOf);
  }
  if (params.glossary) {
    searchParams.set("glossary", params.glossary);
  }
  if (params.glossaryFqn) {
    searchParams.set("glossaryFqn", params.glossaryFqn);
  }
  if (params.q) {
    searchParams.set("q", params.q);
  }
  if (params.entityStatus) {
    appendArrayParam(searchParams, "entityStatus", params.entityStatus);
  }
  if (params.after) {
    searchParams.set("after", params.after);
  }
  if (params.before) {
    searchParams.set("before", params.before);
  }

  return searchParams.toString();
}

function normalizePagingResponse<T>(
  response: GlossaryPagingResponse<T> | T[],
  page: number,
  pageSize: number
): GlossaryTableResult<T> {
  if (Array.isArray(response)) {
    return {
      data: response,
      page,
      page_size: pageSize,
      total: response.length,
    };
  }

  const data = response.data ?? response.items ?? [];
  return {
    data,
    page,
    page_size: pageSize,
    paging: response.paging,
    total: response.paging?.total ?? response.total ?? data.length,
  };
}

function deleteQuery() {
  return buildQuery({ hardDelete: true, recursive: true });
}

function encodeFqn(fqn: string) {
  return encodeURIComponent(fqn);
}

function activityEntityLink(params: GlossaryActivityParams) {
  return `<#E::${params.entityType ?? "glossary"}::${params.entityFqn}>`;
}

export const glossary = {
  addAssetsToGlossaryTerm: (id: string, assets: EntityReference[], dryRun = false) =>
    request<GlossaryTermAssetsResponse>(
      `${API_PREFIX}/glossaryTerms/${encodeURIComponent(id)}/assets/add`,
      {
        body: JSON.stringify({ assets, dryRun } satisfies GlossaryTermAssetsPayload),
        method: "PUT",
      }
    ),
  addGlossaryTermRelation: (id: string, payload: CreateGlossaryTermRelation) =>
    request<Pick<GlossaryTermRelationEdge, "fromId" | "relationType" | "toId">>(
      `${API_PREFIX}/glossaryTerms/${encodeURIComponent(id)}/relatedTerms`,
      {
        body: JSON.stringify(payload),
        method: "POST",
      }
    ),
  removeAssetsFromGlossaryTerm: (id: string, assets: EntityReference[], dryRun = false) =>
    request<GlossaryTermAssetsResponse>(
      `${API_PREFIX}/glossaryTerms/${encodeURIComponent(id)}/assets/remove`,
      {
        body: JSON.stringify({ assets, dryRun } satisfies GlossaryTermAssetsPayload),
        method: "PUT",
      }
    ),
  createGlossary: (payload: CreateGlossary) =>
    request<Glossary>(`${API_PREFIX}/glossaries`, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  createGlossaryTerm: (payload: CreateGlossaryTerm) =>
    request<GlossaryTerm>(`${API_PREFIX}/glossaryTerms`, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  createGlossaryTermsBulk: (bodies: CreateGlossaryTerm[]) =>
    request<GlossaryTerm[]>(`${API_PREFIX}/glossaryTerms/createMany`, {
      body: JSON.stringify(bodies),
      method: "POST",
    }),
  deleteGlossary: (id: string) =>
    request<Glossary | undefined>(
      `${API_PREFIX}/glossaries/${encodeURIComponent(id)}?${deleteQuery()}`,
      { method: "DELETE" }
    ),
  deleteGlossaryTerm: (id: string) =>
    request<GlossaryTerm | undefined>(
      `${API_PREFIX}/glossaryTerms/${encodeURIComponent(id)}?${deleteQuery()}`,
      { method: "DELETE" }
    ),
  getActivityCount: (params: GlossaryActivityParams) =>
    request<FeedCountResponse>(
      `${API_PREFIX}/feed/count?${buildQuery({
        entityLink: activityEntityLink(params),
        taskStatus: params.taskStatus,
        type: params.type,
      })}`,
      { signal: params.signal }
    ),
  getGlossaryById: (id: string, params?: GlossaryDetailParams) =>
    request<Glossary>(
      `${API_PREFIX}/glossaries/${encodeURIComponent(id)}?${buildGlossaryDetailQuery(params)}`,
      { signal: params?.signal }
    ),
  getGlossaryByName: (name: string, params?: GlossaryDetailParams) =>
    request<Glossary>(
      `${API_PREFIX}/glossaries/name/${encodeFqn(name)}?${buildGlossaryDetailQuery(params)}`,
      { signal: params?.signal }
    ),
  getGlossaryTermByFqn: (fqn: string, params?: GlossaryDetailParams) =>
    request<GlossaryTerm>(
      `${API_PREFIX}/glossaryTerms/name/${encodeFqn(fqn)}?${buildGlossaryDetailQuery({
        ...params,
        fields: params?.fields ?? GLOSSARY_TERM_DETAIL_FIELDS,
      })}`,
      { signal: params?.signal }
    ),
  getGlossaryTermsByIds: (ids: string[]) =>
    request<{ data?: GlossaryTerm[] }>(`${API_PREFIX}/glossaryTerms/byIds`, {
      body: JSON.stringify(ids),
      method: "POST",
    }),
  listActivities: (params: GlossaryActivityParams) =>
    request<FeedListResponse>(
      `${API_PREFIX}/feed?${buildQuery({
        after: params.after,
        entityLink: activityEntityLink(params),
        limit: params.limit ?? DEFAULT_PAGE_SIZE,
        taskStatus: params.taskStatus,
        type: params.type,
      })}`,
      { signal: params.signal }
    ),
  listGlossaries: async (params?: GlossaryListParams) => {
    const response = await request<GlossaryPagingResponse<Glossary>>(
      `${API_PREFIX}/glossaries?${buildGlossaryListQuery(params)}`,
      { signal: params?.signal }
    );
    return normalizePagingResponse(response, 1, params?.limit ?? 1000);
  },
  listGlossaryTermRelations: (id: string) =>
    request<{ data?: GlossaryTermRelationEdge[] }>(
      `${API_PREFIX}/glossaryTerms/${encodeURIComponent(id)}/relatedTerms`
    ),
  listGlossaryTerms: async (params: GlossaryTermListParams = {}) => {
    const page = params.page ?? 1;
    const pageSize = params.limit ?? DEFAULT_PAGE_SIZE;
    const response = await request<GlossaryPagingResponse<GlossaryTerm>>(
      `${API_PREFIX}/glossaryTerms?${buildTermListQuery(params)}`,
      {
        signal: params.signal,
      }
    );
    return normalizePagingResponse(response, page, pageSize);
  },
  patchGlossary: (id: string, patch: GlossaryPatchOperation[]) =>
    request<Glossary>(`${API_PREFIX}/glossaries/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
  patchGlossaryTerm: (id: string, patch: GlossaryPatchOperation[]) =>
    request<GlossaryTerm>(`${API_PREFIX}/glossaryTerms/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
  removeGlossaryTermRelation: (id: string, targetTermId: string) =>
    request<{ deleted: boolean }>(
      `${API_PREFIX}/glossaryTerms/${encodeURIComponent(id)}/relatedTerms/${encodeURIComponent(targetTermId)}`,
      { method: "DELETE" }
    ),
  searchGlossaryTerms: async (params: GlossaryTermListParams = {}) => {
    const page = params.page ?? 1;
    const pageSize = params.limit ?? DEFAULT_PAGE_SIZE;
    let response: GlossaryPagingResponse<GlossaryTerm>;
    try {
      response = await request<GlossaryPagingResponse<GlossaryTerm>>(
        `${API_PREFIX}/glossaryTerms/search?${buildTermListQuery(params)}`,
        {
          signal: params.signal,
        }
      );
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 404) {
        throw error;
      }

      response = await request<GlossaryPagingResponse<GlossaryTerm>>(
        `${API_PREFIX}/glossaryTerms?${buildTermListQuery(params)}`,
        { signal: params.signal }
      );
    }
    return normalizePagingResponse(response, page, pageSize);
  },
};
