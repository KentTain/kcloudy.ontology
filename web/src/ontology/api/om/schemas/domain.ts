import type {
  EntityReference,
  SearchAggregations,
  SearchQueryFilter,
  SearchResponse,
  TagLabel,
} from "./explore";
import type { JsonPatchOperation } from "./user";

export type DomainType = "Consumer-aligned" | "Source-aligned" | "Aggregate" | (string & {});

export interface Domain {
  children?: EntityReference[];
  childrenCount?: number;
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domainType?: DomainType;
  entityType?: string;
  experts?: EntityReference[];
  extension?: Record<string, unknown>;
  followers?: EntityReference[];
  fullyQualifiedName?: string;
  id?: string;
  name?: string;
  owner?: EntityReference;
  owners?: EntityReference[];
  parent?: EntityReference;
  style?: {
    coverImage?: {
      position?: { y?: number };
      url?: string;
    };
    color?: string;
    iconURL?: string;
  };
  tags?: TagLabel[];
  type?: string;
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
}

export interface CreateDomain {
  description: string;
  displayName?: string;
  domainType: DomainType;
  experts?: string[];
  name: string;
  owners?: EntityReference[];
  parent?: string;
  style?: {
    color?: string;
    iconURL?: string;
  };
  tags?: TagLabel[];
}

export interface DomainListParams {
  deleted?: boolean;
  page?: number;
  query?: string;
  queryFilter?: DomainSearchQueryFilter;
  signal?: AbortSignal;
  size?: number;
}

export interface DomainDetailParams {
  fields?: string | string[];
  signal?: AbortSignal;
}

export interface DomainHierarchyParams {
  after?: string;
  before?: string;
  deleted?: boolean;
  directChildrenOf?: string;
  fields?: string | string[];
  limit?: number;
  page?: number;
  query?: string;
  signal?: AbortSignal;
}

export interface DomainListResult {
  aggregations?: SearchAggregations;
  items: Domain[];
  page: number;
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
  size: number;
  total: number;
}

export interface DomainDeleteOptions {
  hardDelete?: boolean;
  recursive?: boolean;
}

export interface DomainAssetsPayload {
  assets: EntityReference[];
}

export interface DomainPagingResponse {
  data?: Domain[];
  items?: Domain[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
  total?: number;
}

export type DomainSearchResponse = SearchResponse<Domain>;
export type DomainSearchQueryFilter = SearchQueryFilter;
export type DomainPatchOperation = JsonPatchOperation;
