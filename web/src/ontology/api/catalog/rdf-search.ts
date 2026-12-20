/**
 * 语义检索 API（C7 D1/D2：rdf 前缀 OM RdfResource 契约形态，pgvector 承接无 RDF 依赖）
 */

import { apiClient } from "@/framework/api/client";
import type { SearchHit } from "@/ontology/api/catalog/search";

export interface SemanticSearchResponse {
  data: SearchHit[];
  total: number;
  paging?: { before?: string; after?: string };
}

export interface SimilarEntitiesResponse {
  data: SearchHit[];
  total: number;
  /** 实体缺向量时为 false（data 为空） */
  vectorReady?: boolean;
}

export interface RecommendationsResponse {
  data: SearchHit[];
  total: number;
}

export interface SemanticSearchParams {
  q: string;
  entityType?: string;
  limit?: number;
  offset?: number;
}

export async function semanticSearch(
  params: SemanticSearchParams
): Promise<SemanticSearchResponse> {
  return apiClient.get<SemanticSearchResponse, SemanticSearchResponse>(
    "/ontology/api/v1/rdf/search/semantic",
    {
      params: {
        q: params.q,
        entityType: params.entityType,
        limit: params.limit,
        offset: params.offset,
      },
    }
  );
}

export async function similarEntities(
  entityType: string,
  entityId: string,
  limit = 10
): Promise<SimilarEntitiesResponse> {
  return apiClient.get<SimilarEntitiesResponse, SimilarEntitiesResponse>(
    `/ontology/api/v1/rdf/search/similar/${entityType}/${entityId}`,
    { params: { limit } }
  );
}

export async function recommendations(
  userId: string,
  limit = 10
): Promise<RecommendationsResponse> {
  return apiClient.get<RecommendationsResponse, RecommendationsResponse>(
    `/ontology/api/v1/rdf/search/recommendations/${userId}`,
    { params: { limit } }
  );
}

/** 术语建议候选（C14 D1：实体向量 seed → glossaryTerm 近邻 + 共现加分） */
export interface TermSuggestion {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string | null;
  description?: string | null;
  score: number;
  reasons: string[];
}

export interface TermSuggestionsResponse {
  data: TermSuggestion[];
  total: number;
  /** 实体或术语侧缺向量时为 false（data 为空，前端降级「暂无推荐」） */
  vectorReady?: boolean;
}

export async function termSuggestions(
  entityType: string,
  entityId: string,
  limit = 10
): Promise<TermSuggestionsResponse> {
  return apiClient.get<TermSuggestionsResponse, TermSuggestionsResponse>(
    `/ontology/api/v1/rdf/search/termSuggestions/${entityType}/${entityId}`,
    { params: { limit } }
  );
}
