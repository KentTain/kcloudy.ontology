import { ApiError, request } from "../metadata-client";
import type {
  GlossaryTerm,
  GlossaryTermsAssetCountsParams,
  GlossaryTermsAssetCountsResponse,
  GlossaryTermsByIdsParams,
  Metric,
  MetricsListParams,
  MetricsListResponse,
  OntologyAssetSearchParams,
  OntologyAssetSearchResult,
  OntologyTermResolutionResult,
  RdfEntityGraphParams,
  RdfExportParams,
  RdfGraphData,
  RdfGraphParams,
  RdfStatusResponse,
} from "../schemas";
import { explore } from "./explore";

const API_PREFIX = "/api/v1";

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

function normalizeAssetCounts(response: GlossaryTermsAssetCountsResponse): Record<string, number> {
  if ("counts" in response && response.counts && typeof response.counts === "object") {
    return response.counts as Record<string, number>;
  }
  if ("data" in response && response.data && typeof response.data === "object") {
    return response.data as Record<string, number>;
  }
  return response as Record<string, number>;
}

function normalizeTermsByIds(
  response: OntologyTermResolutionResult | GlossaryTerm[]
): GlossaryTerm[] {
  if (Array.isArray(response)) {
    return response;
  }
  return response.data ?? response.items ?? [];
}

function normalizeMetrics(response: MetricsListResponse | Metric[]): Metric[] {
  if (Array.isArray(response)) {
    return response;
  }
  return response.data ?? response.items ?? [];
}

export const ontology = {
  checkRdfEnabled: async (signal?: AbortSignal) => {
    const response = await request<RdfStatusResponse>(`${API_PREFIX}/rdf/status`, {
      signal,
    });

    if (response.enabled !== undefined) {
      return Boolean(response.enabled);
    }
    if (response.rdfEnabled !== undefined) {
      return Boolean(response.rdfEnabled);
    }
    return response.status === true || response.status === "enabled";
  },
  exportGlossaryAsOntology: (params: RdfExportParams) =>
    request<string>(
      `${API_PREFIX}/rdf/glossary/${encodeURIComponent(params.glossaryId)}/export?${buildQuery({ format: params.format })}`,
      {
        headers: { Accept: "*/*" },
        signal: params.signal,
      }
    ),
  getGlossaryTermGraph: (params: RdfGraphParams = {}) =>
    request<RdfGraphData>(
      `${API_PREFIX}/rdf/glossary/graph?${buildQuery({
        glossaryId: params.glossaryId,
        includeIsolated: params.includeIsolated,
        limit: params.limit,
        offset: params.offset,
        termId: params.termId,
      })}`,
      { signal: params.signal }
    ),
  getEntityGraph: (params: RdfEntityGraphParams) =>
    request<RdfGraphData>(
      `${API_PREFIX}/rdf/graph/explore?${buildQuery({
        depth: params.depth ?? 1,
        entityId: params.entityId,
        entityType: params.entityType,
        entityTypes: params.entityTypes,
        relationshipTypes: params.relationshipTypes,
      })}`,
      { signal: params.signal }
    ),
  exportEntityGraph: (params: RdfEntityGraphParams) =>
    request<string>(
      `${API_PREFIX}/rdf/graph/explore/export?${buildQuery({
        depth: params.depth ?? 1,
        entityId: params.entityId,
        entityType: params.entityType,
        entityTypes: params.entityTypes,
        format: params.format ?? "jsonld",
        relationshipTypes: params.relationshipTypes,
      })}`,
      {
        headers: {
          Accept: params.format === "turtle" ? "text/turtle" : "application/ld+json",
        },
        signal: params.signal,
      }
    ),
  getGlossaryTermsAssetCounts: async (params: GlossaryTermsAssetCountsParams = {}) => {
    const response = await request<GlossaryTermsAssetCountsResponse>(
      `${API_PREFIX}/glossaryTerms/assetCounts?${buildQuery({
        glossaryFqn: params.glossaryFqn,
      })}`,
      { signal: params.signal }
    );
    return normalizeAssetCounts(response);
  },
  getGlossaryTermsByIds: async (params: GlossaryTermsByIdsParams) => {
    const query = buildQuery({
      fields: params.fields,
      ids: params.ids,
    });
    let response: OntologyTermResolutionResult | GlossaryTerm[];
    try {
      response = await request<OntologyTermResolutionResult | GlossaryTerm[]>(
        `${API_PREFIX}/glossaryTerms/byIds?${query}`,
        { signal: params.signal }
      );
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 404) {
        throw error;
      }
      response = await request<OntologyTermResolutionResult | GlossaryTerm[]>(
        `${API_PREFIX}/glossaryTerms/batch?${query}`,
        { signal: params.signal }
      );
    }
    return normalizeTermsByIds(response);
  },
  listMetrics: async (params: MetricsListParams = {}) => {
    const response = await request<MetricsListResponse | Metric[]>(
      `${API_PREFIX}/metrics?${buildQuery({
        fields: params.fields,
        limit: params.limit ?? 1000,
        offset: params.offset ?? 0,
      })}`,
      { signal: params.signal }
    );
    return normalizeMetrics(response);
  },
  searchAssetsByTerm: async (
    params: OntologyAssetSearchParams
  ): Promise<OntologyAssetSearchResult> => {
    const response = await explore.search(
      {
        deleted: false,
        from: params.from ?? 0,
        index: "dataAsset",
        query: "*",
        queryFilter: {
          query: {
            bool: {
              must: [
                {
                  term: {
                    "tags.tagFQN": params.termFqn,
                  },
                },
              ],
            },
          },
        },
        size: params.size ?? 1000,
        trackTotalHits: true,
      },
      { signal: params.signal }
    );

    return {
      items: response.hits.hits.map((hit) => hit._source),
      total: response.hits.total.value,
    };
  },
};
