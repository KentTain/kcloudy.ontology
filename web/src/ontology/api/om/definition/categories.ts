import { request } from "../metadata-client";
import type {
  CategoryPagingResponse,
  CategoryTableResult,
  Classification,
  ClassificationDetailParams,
  ClassificationListParams,
  CreateClassification,
  CreateTag,
  EntityReference,
  JsonPatchOperation,
  Tag,
  TagAssetsPayload,
  TagAssetsResponse,
  TagListParams,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 10;
const CLASSIFICATION_FIELDS = ["termCount", "owners", "domains"];
const CLASSIFICATION_DETAIL_FIELDS = ["owners", "usageCount", "termCount", "domains"];
const TAG_FIELDS = ["usageCount", "owners", "domains"];

function appendArrayParam(params: URLSearchParams, key: string, value?: string | string[]) {
  if (!value) {
    return;
  }
  params.set(key, Array.isArray(value) ? value.join(",") : value);
}

function buildClassificationsQuery(params: ClassificationListParams = {}) {
  const searchParams = new URLSearchParams();
  appendArrayParam(searchParams, "fields", params.fields ?? CLASSIFICATION_FIELDS);
  searchParams.set("limit", String(params.limit ?? 1000));
  return searchParams.toString();
}

function buildClassificationDetailQuery(params: ClassificationDetailParams = {}) {
  const searchParams = new URLSearchParams();
  appendArrayParam(searchParams, "fields", params.fields ?? CLASSIFICATION_DETAIL_FIELDS);
  return searchParams.toString();
}

function buildTagsQuery(params: TagListParams = {}) {
  const limit = params.limit ?? DEFAULT_PAGE_SIZE;
  const page = params.page ?? 1;
  const searchParams = new URLSearchParams();

  appendArrayParam(searchParams, "fields", params.fields ?? TAG_FIELDS);
  searchParams.set("limit", String(limit));
  searchParams.set("offset", String(params.offset ?? (page - 1) * limit));

  if (params.parent) {
    searchParams.set("parent", params.parent);
  }
  if (params.after) {
    searchParams.set("after", params.after);
  }
  if (params.before) {
    searchParams.set("before", params.before);
  }
  if (params.disabled !== undefined) {
    searchParams.set("disabled", String(params.disabled));
  }

  return searchParams.toString();
}

function normalizePagingResponse<T>(
  response: CategoryPagingResponse<T> | T[],
  page: number,
  pageSize: number
): CategoryTableResult<T> {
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
    total: response.paging?.total ?? response.total ?? data.length,
  };
}

function deleteQuery() {
  const params = new URLSearchParams();
  params.set("recursive", "true");
  params.set("hardDelete", "true");
  return params.toString();
}

export const categories = {
  createClassification: (payload: CreateClassification) =>
    request<Classification>(`${API_PREFIX}/classifications`, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  createTag: (payload: CreateTag) =>
    request<Tag>(`${API_PREFIX}/tags`, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  deleteClassification: (id: string) =>
    request<Classification | undefined>(
      `${API_PREFIX}/classifications/${encodeURIComponent(id)}?${deleteQuery()}`,
      { method: "DELETE" }
    ),
  deleteTag: (id: string) =>
    request<Tag | undefined>(`${API_PREFIX}/tags/${encodeURIComponent(id)}?${deleteQuery()}`, {
      method: "DELETE",
    }),
  addAssetsToTag: (id: string, assets: EntityReference[], dryRun = false) =>
    request<TagAssetsResponse>(`${API_PREFIX}/tags/${encodeURIComponent(id)}/assets/add`, {
      body: JSON.stringify({
        assets,
        dryRun,
      } satisfies TagAssetsPayload),
      method: "PUT",
    }),
  removeAssetsFromTag: (id: string, assets: EntityReference[], dryRun = false) =>
    request<TagAssetsResponse>(`${API_PREFIX}/tags/${encodeURIComponent(id)}/assets/remove`, {
      body: JSON.stringify({
        assets,
        dryRun,
      } satisfies TagAssetsPayload),
      method: "PUT",
    }),
  getClassificationByName: (name: string, params?: ClassificationDetailParams) =>
    request<Classification>(
      `${API_PREFIX}/classifications/name/${encodeURIComponent(name)}?${buildClassificationDetailQuery(params)}`,
      {
        signal: params?.signal,
      }
    ),
  getTagByFqn: (fqn: string, params?: ClassificationDetailParams) =>
    request<Tag>(
      `${API_PREFIX}/tags/name/${encodeURIComponent(fqn)}?${buildClassificationDetailQuery(params)}`,
      { signal: params?.signal }
    ),
  listClassifications: async (params?: ClassificationListParams) => {
    const response = await request<CategoryPagingResponse<Classification>>(
      `${API_PREFIX}/classifications?${buildClassificationsQuery(params)}`,
      {
        signal: params?.signal,
      }
    );
    return normalizePagingResponse(response, 1, params?.limit ?? 1000);
  },
  listTags: async (params: TagListParams = {}) => {
    const page = params.page ?? 1;
    const pageSize = params.limit ?? DEFAULT_PAGE_SIZE;
    const response = await request<CategoryPagingResponse<Tag>>(
      `${API_PREFIX}/tags?${buildTagsQuery(params)}`,
      { signal: params.signal }
    );
    return normalizePagingResponse(response, page, pageSize);
  },
  patchClassification: (id: string, patch: JsonPatchOperation[]) =>
    request<Classification>(`${API_PREFIX}/classifications/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
  patchTag: (id: string, patch: JsonPatchOperation[]) =>
    request<Tag>(`${API_PREFIX}/tags/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
};
