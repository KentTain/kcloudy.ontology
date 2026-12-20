import type { RouteLocationRaw } from "vue-router";

import type { MetadataAssetType } from "@/ontology/api/om/models/metadata-asset";
import type {
  EntityReference,
  MetadataAsset,
  SearchQueryFilter,
  TagLabel,
} from "@/ontology/api/om/schemas";

export type AssetManagerContext =
  | "explore"
  | "tag-assets"
  | "glossary-assets"
  | "domain-assets"
  | "data-product-assets"
  | "custom";

export type AssetSelectionMode = "none" | "single" | "multiple";

export type AssetSortOrder = "asc" | "desc";

export type AssetTableColumnId =
  | "actions"
  | "type"
  | "description"
  | "service"
  | "owners"
  | "domains"
  | "glossaryTerms"
  | "tags"
  | "certification";

export type AssetColumnVisibility = Partial<Record<AssetTableColumnId, boolean>>;

export type AssetEntityType =
  | MetadataAssetType
  | "apiService"
  | "dashboardService"
  | "databaseService"
  | "driveService"
  | "glossary"
  | "messagingService"
  | "metadataService"
  | "mlModelService"
  | "mlmodelService"
  | "pipelineService"
  | "searchService"
  | "storageService";

export interface AssetQueryFilter {
  field: string;
  value: string | string[];
}

export interface AssetQuery {
  entityTypes?: AssetEntityType[];
  filters?: AssetQueryFilter[];
  includeDeleted?: boolean;
  keyword?: string;
  rawQueryFilter?: SearchQueryFilter;
  searchIndex?: string | string[];
  sortField?: string;
  sortOrder?: AssetSortOrder;
}

export interface AssetRecord {
  database?: EntityReference | string;
  databaseSchema?: EntityReference | string;
  dataProducts?: EntityReference[];
  deleted?: boolean;
  deprecated?: boolean;
  description?: string;
  displayName?: string;
  domains?: EntityReference[];
  entityType: AssetEntityType;
  fullyQualifiedName: string;
  glossaryTerms: TagLabel[];
  id: string;
  name?: string;
  owners: EntityReference[];
  raw: MetadataAsset;
  service?: EntityReference;
  serviceType?: string;
  tags: TagLabel[];
  tier?: TagLabel;
  updatedAt?: number | string;
  updatedBy?: string;
}

export interface AssetEntityConfig {
  defaultSortField?: string;
  detailRoute?: (asset: AssetRecord) => RouteLocationRaw | undefined;
  editableFields: Array<"displayName" | "description" | "owners" | "domains" | "tags">;
  entityType: AssetEntityType;
  icon: string;
  label: string;
  patchDisplayName: boolean;
  pluralLabel: string;
  readOnly?: boolean;
  searchIndex: string;
  supported: boolean;
}

export interface AssetPageResult {
  items: AssetRecord[];
  page: number;
  pageSize: number;
  total: number;
}

export interface AssetMetadataEditValues {
  description: string;
  displayName: string;
  domain?: EntityReference;
  glossaryTerms: TagLabel[];
  owners: EntityReference[];
  tags: TagLabel[];
  tier?: TagLabel;
}

export type AssetPageFetcher = (
  page: number,
  pageSize: number,
  signal: AbortSignal
) => Promise<AssetPageResult>;
