import type { OpenMetadataCsvExportResponse, SuccessExtra } from "./base";
import type { TableEntity } from "./database";
import type { EntityReference, SearchQueryFilter, TagLabel } from "./explore";
import type { ServiceUsageSummary } from "./settings-services";

export interface TableConstraint {
  children?: TableConstraint[];
  columnName?: string;
  constraintType?: string;
  name?: string;
  referenceColumns?: string[];
}

export interface TableDataModel {
  dbtSourceProject?: string;
  path?: string;
  rawSql?: string;
  sql?: string;
}

export interface TableJoin {
  columnName?: string;
  targetColumn?: string;
  targetTable?: EntityReference;
}

export interface TableJoins {
  leftJoins?: TableJoin[];
  nonEquiJoins?: TableJoin[];
  rightJoins?: TableJoin[];
  selfJoins?: TableJoin[];
}

export interface TableColumn {
  children?: TableColumn[];
  constraint?: string;
  customMetrics?: unknown[];
  dataLength?: number;
  dataType?: string;
  dataTypeDisplay?: string;
  description?: string;
  displayName?: string;
  extension?: Record<string, unknown>;
  fullyQualifiedName?: string;
  name: string;
  ordinalPosition?: number;
  profile?: TableColumnProfile;
  tags?: TagLabel[];
}

export interface TableColumnProfile {
  distinctProportion?: number | null;
  name?: string;
  nullProportion?: number | null;
  timestamp?: number;
  uniqueProportion?: number | null;
  valuesCount?: number | null;
}

export type TableCsvExportResponse = OpenMetadataCsvExportResponse;

export interface TableDetailEntity extends Omit<TableEntity, "certification"> {
  certification?: {
    tagLabel?: TagLabel;
  };
  columns?: TableColumn[];
  database?: EntityReference;
  databaseSchema?: EntityReference;
  dataModel?: TableDataModel;
  dataProducts?: EntityReference[];
  deleted?: boolean;
  domains?: EntityReference[];
  extension?: Record<string, unknown>;
  followers?: EntityReference[];
  joins?: TableJoins;
  retentionPeriod?: string;
  schemaDefinition?: string;
  service?: EntityReference;
  serviceType?: string;
  tableConstraints?: TableConstraint[];
  tableType?: string;
  testSuite?: EntityReference;
  usageSummary?: ServiceUsageSummary;
  votes?: {
    downVoters?: EntityReference[];
    downVotes?: number;
    upVoters?: EntityReference[];
    upVotes?: number;
  };
}

export interface TableSampleData {
  columns?: Array<{ name: string; dataType?: string } | string>;
  rows?: unknown[][];
}

export interface TableQueryEntity {
  description?: string;
  displayName?: string;
  duration?: number;
  entityLink?: string;
  fullyQualifiedName?: string;
  id?: string;
  name?: string;
  owners?: EntityReference[];
  query?: string;
  queryDate?: number;
  queryUsedIn?: unknown[];
  tags?: TagLabel[];
  users?: EntityReference[];
  votes?: {
    downVoters?: EntityReference[];
    downVotes?: number;
    upVoters?: EntityReference[];
    upVotes?: number;
  };
}

export interface TableProfileEntry {
  [key: string]: unknown;
}

export interface TableProfilerConfig {
  [key: string]: unknown;
}

export interface TableColumnsResponse {
  data: TableColumn[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export interface TableQuerySearchResponse {
  data: TableQueryEntity[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export interface TableSampleDataResponse {
  data?: TableSampleData;
}

export interface TableProfileResponse {
  data?: TableProfileEntry[];
}

export interface TableColumnProfileResponse {
  data?: TableProfileEntry[];
}

export type TableQuerySearchFilter = SearchQueryFilter;
export type TableQuerySearchResult = SuccessExtra<TableQueryEntity[]>;
export type TableColumnsResult = SuccessExtra<TableColumn[]>;
export type TableDetailResult = TableDetailEntity;

export interface TableQuerySearchParams {
  after?: string;
  before?: string;
  deleted?: boolean;
  entityType?: string;
  from?: number;
  include?: "all" | "deleted" | "non-deleted";
  limit?: number;
  query?: string;
  queryFilter?: SearchQueryFilter;
  signal?: AbortSignal;
  sortField?: string;
  sortOrder?: "asc" | "desc";
  tableFqn?: string;
  tableId?: string;
  trackTotalHits?: boolean;
}

export interface TableColumnSearchParams {
  columnFqn?: string;
  deleted?: boolean;
  from?: number;
  include?: "all" | "deleted" | "non-deleted";
  limit?: number;
  query?: string;
  queryFilter?: SearchQueryFilter;
  signal?: AbortSignal;
  sortBy?: string;
  sortOrder?: "asc" | "desc";
  tableFqn?: string;
  tableId?: string;
  trackTotalHits?: boolean;
}

export interface TableSampleDataParams {
  rowLimit?: number;
  signal?: AbortSignal;
}

export interface TableDeleteParams {
  hardDelete?: boolean;
  recursive?: boolean;
}

export interface TableVotePayload {
  updatedVoteType: "unVoted" | "votedDown" | "votedUp";
}
