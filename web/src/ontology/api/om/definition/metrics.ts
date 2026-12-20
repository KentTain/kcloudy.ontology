import { request } from "../metadata-client";
import type {
  AssetMetricsResponse,
  CreateMetric,
  CreateMetricAnnouncement,
  FeedThread,
  JsonPatchOperation,
  Metric,
  MetricAnnouncementListParams,
  MetricAnnouncementListResponse,
  MetricAssetListParams,
  MetricAssetsResponse,
  MetricDeleteOptions,
  MetricEntityRef,
  MetricListParams,
  MetricListResponse,
  MetricListResult,
  MetricObservabilityResponse,
  UpdateMetric,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 10;
const METRIC_DETAIL_FIELDS =
  "owners,followers,tags,domains,dataProducts,votes,extension,relatedMetrics,reviewers,certification";
const METRICS_URL = `${API_PREFIX}/metrics`;
const FEED_URL = `${API_PREFIX}/feed`;
const JSON_PATCH_HEADERS = {
  "Content-Type": "application/json-patch+json",
};

const METRIC_PATCH_FIELDS: Array<keyof UpdateMetric> = [
  "name",
  "displayName",
  "description",
  "granularity",
  "metricType",
  "unitOfMeasurement",
  "customUnitOfMeasurement",
  "metricExpression",
  "owners",
  "domains",
  "tags",
  "certification",
];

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

function valuesEqual(left: unknown, right: unknown) {
  return JSON.stringify(left ?? null) === JSON.stringify(right ?? null);
}

function escapeJsonPointer(value: string) {
  return value.replace(/~/g, "~0").replace(/\//g, "~1");
}

function buildPatchOperations<T extends Record<string, unknown>>(
  original: T,
  updates: Partial<T>,
  fields: string[]
): JsonPatchOperation[] {
  const operations: JsonPatchOperation[] = [];

  for (const field of fields) {
    if (!(field in updates)) {
      continue;
    }

    const nextValue = updates[field];
    const currentValue = original[field];
    const path = `/${escapeJsonPointer(field)}`;

    if (nextValue === undefined || nextValue === null) {
      if (currentValue !== undefined && currentValue !== null) {
        operations.push({ op: "remove", path });
      }
      continue;
    }

    if (valuesEqual(currentValue, nextValue)) {
      continue;
    }

    operations.push({
      op: currentValue === undefined ? "add" : "replace",
      path,
      value: nextValue,
    });
  }

  return operations;
}

function normalizeMetricList(
  response: MetricListResponse | Metric[],
  page: number,
  size: number
): MetricListResult {
  if (Array.isArray(response)) {
    return {
      items: response,
      page,
      size,
      total: response.length,
    };
  }

  const items = response.data ?? response.items ?? [];
  return {
    items,
    page,
    size,
    total: response.paging?.total ?? response.total ?? items.length,
  };
}

function buildDeleteQuery(options: MetricDeleteOptions = {}) {
  return buildQuery({
    hardDelete: options.hardDelete ?? false,
    recursive: options.recursive ?? true,
  });
}

export const metrics = {
  addMetricAssets: (fqn: string, assets: MetricEntityRef[]) =>
    request<{ failed: MetricEntityRef[]; success: MetricEntityRef[] }>(
      `${METRICS_URL}/${encodeURIComponent(fqn)}/assets/add`,
      { body: JSON.stringify({ assets }), method: "PUT" }
    ),
  createMetric: (payload: CreateMetric) =>
    request<Metric>(METRICS_URL, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  createMetricAnnouncement: (payload: CreateMetricAnnouncement) =>
    request<FeedThread>(FEED_URL, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  deleteMetric: (id: string, options?: MetricDeleteOptions) =>
    request<Metric | undefined>(
      `${METRICS_URL}/${encodeURIComponent(id)}?${buildDeleteQuery(options)}`,
      { method: "DELETE" }
    ),
  deleteMetricAnnouncement: (threadId: string) =>
    request<FeedThread | undefined>(`${FEED_URL}/${encodeURIComponent(threadId)}`, {
      method: "DELETE",
    }),
  getMetricByFqn: (fqn: string, params: MetricListParams = {}) =>
    request<Metric>(
      `${METRICS_URL}/name/${encodeURIComponent(fqn)}?${buildQuery({
        fields: params.fields ?? METRIC_DETAIL_FIELDS,
        include: params.include ?? "all",
      })}`,
      { signal: params.signal }
    ),
  getMetricObservability: (id: string) =>
    request<MetricObservabilityResponse>(`${METRICS_URL}/${encodeURIComponent(id)}/observability`),
  listCustomUnitsOfMeasurement: () => request<string[]>(`${METRICS_URL}/customUnits`),
  listMetricAnnouncements: async (
    params: MetricAnnouncementListParams
  ): Promise<MetricAnnouncementListResponse> =>
    request<MetricAnnouncementListResponse>(
      `${FEED_URL}?${buildQuery({
        after: params.after,
        entityLink: params.entityLink,
        limit: params.limit ?? 50,
        type: params.type ?? "Announcement",
      })}`,
      { signal: params.signal }
    ),
  listMetrics: async ({
    page = 1,
    signal,
    size = DEFAULT_PAGE_SIZE,
    ...params
  }: MetricListParams): Promise<MetricListResult> => {
    const response = await request<MetricListResponse | Metric[]>(
      `${METRICS_URL}?${buildQuery({
        fields: params.fields ?? ["owners", "tags"],
        include: params.include ?? "all",
        limit: params.limit ?? size,
        offset: params.offset ?? (page - 1) * size,
      })}`,
      { signal }
    );

    return normalizeMetricList(response, page, size);
  },
  listMetricAssets: (id: string, params: MetricAssetListParams = {}) =>
    request<MetricAssetsResponse>(
      `${METRICS_URL}/${encodeURIComponent(id)}/assets?${buildQuery({
        direction: params.direction,
        entityType: params.entityType,
        limit: params.limit,
        offset: params.offset,
        q: params.q,
      })}`,
      { signal: params.signal }
    ),
  listMetricsByAsset: (collection: string, assetRef: string) =>
    request<AssetMetricsResponse>(
      `${METRICS_URL}/byAsset/${encodeURIComponent(collection)}/${assetRef
        .split("/")
        .map(encodeURIComponent)
        .join("/")}`
    ),
  patchMetric: (id: string, patch: JsonPatchOperation[]) =>
    request<Metric>(`${METRICS_URL}/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: JSON_PATCH_HEADERS,
      method: "PATCH",
    }),
  patchMetricAnnouncement: (threadId: string, patch: JsonPatchOperation[]) =>
    request<FeedThread>(`${FEED_URL}/${encodeURIComponent(threadId)}`, {
      body: JSON.stringify(patch),
      headers: JSON_PATCH_HEADERS,
      method: "PATCH",
    }),
  removeMetricAssets: (fqn: string, assets: MetricEntityRef[]) =>
    request<{ failed: MetricEntityRef[]; success: MetricEntityRef[] }>(
      `${METRICS_URL}/${encodeURIComponent(fqn)}/assets/remove`,
      { body: JSON.stringify({ assets }), method: "PUT" }
    ),
  updateMetric: (original: Metric, payload: UpdateMetric): Promise<Metric> => {
    if (!original.id) {
      return Promise.reject(new Error("指标缺少 id，无法更新"));
    }

    const patch = buildPatchOperations(
      original as unknown as Record<string, unknown>,
      payload as Record<string, unknown>,
      METRIC_PATCH_FIELDS
    );
    if (patch.length === 0) {
      return Promise.resolve(original);
    }

    return metrics.patchMetric(original.id, patch);
  },
  updateMetricAnnouncement: (
    original: FeedThread,
    updates: Pick<FeedThread, "announcement" | "message">
  ): Promise<FeedThread> => {
    const patch = buildPatchOperations(
      original as unknown as Record<string, unknown>,
      updates as Record<string, unknown>,
      ["message", "announcement"]
    );
    if (patch.length === 0) {
      return Promise.resolve(original);
    }

    return metrics.patchMetricAnnouncement(original.id, patch);
  },
};
