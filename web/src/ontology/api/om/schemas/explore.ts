import type { MetadataAssetType } from "../models/metadata-asset";

export interface EntityReference {
  deleted?: boolean;
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  id?: string;
  name?: string;
  type?: string;
}

export interface TagLabel {
  description?: string;
  displayName?: string;
  labelType?: string;
  name?: string;
  source?: "Classification" | "Glossary" | string;
  state?: string;
  style?: {
    color?: string;
    iconURL?: string;
  };
  tagFQN: string;
}

export interface MetadataAsset {
  columns?: Array<{ dataType?: string; description?: string; name: string }>;
  database?: EntityReference;
  databaseSchema?: EntityReference;
  dataProducts?: EntityReference[];
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: EntityReference[];
  entityType?: MetadataAssetType | string;
  fullyQualifiedName?: string;
  id?: string;
  name: string;
  owner?: EntityReference;
  owners?: EntityReference[];
  service?: EntityReference;
  serviceType?: string;
  style?: {
    color?: string;
    iconURL?: string;
  };
  tags?: TagLabel[];
  testSuite?: EntityReference;
  tier?: TagLabel;
  type?: MetadataAssetType | string;
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
}

export interface SearchBucket {
  doc_count: number;
  key: string;
}

export interface SearchAggregation {
  buckets: SearchBucket[];
}

export type SearchAggregations = Record<string, SearchAggregation>;

export interface SearchHit<T = MetadataAsset> {
  _id?: string;
  _index?: string;
  _score?: number;
  _source: T;
  highlight?: Record<string, string[]>;
}

export interface SearchResponse<T = MetadataAsset> {
  aggregations?: SearchAggregations;
  /** includeTopHit 时后端附带的首条命中原文档（OM search 附加字段） */
  topHit?: unknown;
  hits: {
    hits: SearchHit<T>[];
    total: {
      relation?: string;
      value: number;
    };
  };
}

export interface SearchQueryFilter {
  query?: {
    bool?: {
      minimum_should_match?: number;
      must?: unknown;
      must_not?: unknown;
      should?: unknown;
    };
  };
}

export interface ExploreSearchParams {
  deleted?: boolean;
  excludeSourceFields?: string[];
  fetchSource?: boolean;
  from?: number;
  index: string | string[];
  page?: number;
  query?: string;
  queryFilter?: SearchQueryFilter;
  size?: number;
  sortField?: string;
  sortOrder?: "asc" | "desc";
  trackTotalHits?: boolean;
}

export interface ExploreTreeNodeMeta {
  assetType?: MetadataAssetType;
  bucketField?: string;
  bucketValue?: string;
  filterFields: Array<{ key: string; value: string | string[] }>;
  isStatic?: boolean;
  rootAssetType?: MetadataAssetType;
  rootSearchIndex?: string;
  searchIndex?: string;
}

export interface ExploreTreeNode {
  children?: ExploreTreeNode[];
  count?: number;
  id: string;
  isLeaf?: boolean;
  label: string;
  meta: ExploreTreeNodeMeta;
}

export interface ExploreListResult {
  items: MetadataAsset[];
  page: number;
  size: number;
  total: number;
}

export interface ExploreMetadataUpdate {
  tags?: TagLabel[];
}
