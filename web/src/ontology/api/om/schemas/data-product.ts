import type { EntityReference, SearchAggregations, SearchResponse, TagLabel } from "./explore";
import type { JsonPatchOperation } from "./user";

export interface DataProductCertification {
  appliedDate?: number;
  expiryDate?: number;
  tagLabel?: TagLabel;
}

export interface DataProduct {
  assets?: EntityReference[];
  certification?: DataProductCertification | TagLabel;
  consumesFrom?: EntityReference[];
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: EntityReference[];
  entityStatus?: string;
  entityType?: string;
  experts?: EntityReference[];
  extension?: Record<string, unknown>;
  followers?: EntityReference[];
  fullyQualifiedName?: string;
  href?: string;
  id?: string;
  lifecycleStage?: string;
  name?: string;
  owners?: EntityReference[];
  providesTo?: EntityReference[];
  reviewers?: EntityReference[];
  sla?: unknown;
  style?: {
    color?: string;
    coverImage?: {
      position?: string | { y?: number };
      url?: string;
    };
    iconURL?: string;
  };
  tags?: TagLabel[];
  type?: string;
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
  votes?: unknown;
}

export interface CreateDataProduct {
  certification?: DataProductCertification;
  description: string;
  displayName?: string;
  domains?: string[];
  experts?: string[];
  name: string;
  owners?: EntityReference[];
  style?: {
    color?: string;
    iconURL?: string;
  };
  tags?: TagLabel[];
}

export interface DataProductListParams {
  deleted?: boolean;
  domainFqn?: string;
  page?: number;
  query?: string;
  queryFilter?: import("./explore").SearchQueryFilter;
  signal?: AbortSignal;
  size?: number;
}

export interface DataProductListResult {
  aggregations?: SearchAggregations;
  items: DataProduct[];
  page: number;
  size: number;
  total: number;
}

export interface DataProductDeleteOptions {
  hardDelete?: boolean;
  recursive?: boolean;
}

export interface DataProductDetailParams {
  fields?: string | string[];
  include?: "all" | "deleted" | "non-deleted";
  includeRelations?: string;
  signal?: AbortSignal;
}

export interface DataProductRelationPayload {
  assets: EntityReference[];
}

export interface DataProductPort extends EntityReference {
  domains?: EntityReference[];
  entityType?: string;
  extension?: Record<string, unknown>;
  owners?: EntityReference[];
  tags?: TagLabel[];
}

export interface DataProductPortsPaging {
  limit?: number;
  offset?: number;
  total?: number;
}

export interface DataProductPortsResponse {
  data: DataProductPort[];
  paging?: DataProductPortsPaging;
}

export interface DataProductPortsViewResponse {
  entity?: EntityReference;
  inputPorts: DataProductPortsResponse;
  outputPorts: DataProductPortsResponse;
}

export type DataProductSearchResponse = SearchResponse<DataProduct>;
export type DataProductPatchOperation = JsonPatchOperation;
