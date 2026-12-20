import type { OpenMetadataCsvExportResponse, SuccessExtra } from "./base";
import type { FeedCountResponse } from "./glossary";
import type { FeedListResponse } from "./my-data";
import type {
  IncludeDeletedMode,
  ServiceUsageSummary,
  SettingsEntityReference,
  SettingsSearchResponse,
  SettingsTagLabel,
} from "./settings-services";
import type { JsonPatchOperation } from "./user";

export interface DatabaseVotes {
  downVoters?: SettingsEntityReference[];
  downVotes?: number;
  upVoters?: SettingsEntityReference[];
  upVotes?: number;
}

export interface DatabaseSchemaCertification {
  appliedDate?: number;
  expiryDate?: number;
  tagLabel?: SettingsTagLabel;
}

export interface DatabaseCertification {
  appliedDate: number;
  expiryDate: number;
  tagLabel: SettingsTagLabel;
}

export interface DatabaseEntity {
  certification?: DatabaseCertification | SettingsTagLabel;
  databaseProfilerConfig?: Record<string, unknown>;
  dataProducts?: SettingsEntityReference[];
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: SettingsEntityReference[];
  extension?: Record<string, unknown>;
  followers?: SettingsEntityReference[];
  fullyQualifiedName?: string;
  href?: string;
  id?: string;
  name: string;
  owners?: SettingsEntityReference[];
  service?: SettingsEntityReference;
  serviceType?: string;
  tags?: SettingsTagLabel[];
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
  votes?: DatabaseVotes;
}

export interface DatabaseSchemaEntity {
  certification?: DatabaseSchemaCertification | SettingsTagLabel;
  database?: SettingsEntityReference;
  databaseSchemaProfilerConfig?: Record<string, unknown>;
  dataProducts?: SettingsEntityReference[];
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: SettingsEntityReference[];
  extension?: Record<string, unknown>;
  followers?: SettingsEntityReference[];
  fullyQualifiedName?: string;
  href?: string;
  id?: string;
  name: string;
  owners?: SettingsEntityReference[];
  service?: SettingsEntityReference;
  tags?: SettingsTagLabel[];
  updatedAt?: number;
  updatedBy?: string;
  usageSummary?: ServiceUsageSummary;
  version?: number;
  votes?: DatabaseVotes;
}

export interface TableEntity {
  aliases?: string[];
  certification?: SettingsTagLabel;
  database?: SettingsEntityReference;
  databaseSchema?: SettingsEntityReference;
  dataProducts?: SettingsEntityReference[];
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: SettingsEntityReference[];
  fullyQualifiedName?: string;
  href?: string;
  id?: string;
  name: string;
  owners?: SettingsEntityReference[];
  service?: SettingsEntityReference;
  tags?: SettingsTagLabel[];
  updatedAt?: number;
  updatedBy?: string;
  usageSummary?: ServiceUsageSummary;
  version?: number;
}

export interface StoredProcedureEntity {
  database?: SettingsEntityReference;
  databaseSchema?: SettingsEntityReference;
  deleted?: boolean;
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  href?: string;
  id?: string;
  name: string;
  service?: SettingsEntityReference;
  tags?: SettingsTagLabel[];
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
}

export interface DatabaseSchemaListResponse {
  data: DatabaseSchemaEntity[];
  paging?: DatabasePaging;
}

export interface TableListResponse {
  data: TableEntity[];
  paging?: DatabasePaging;
}

export interface StoredProcedureListResponse {
  data: StoredProcedureEntity[];
  paging?: DatabasePaging;
}

export interface DatabasePaging {
  after?: string;
  before?: string;
  total?: number;
}

export interface DatabaseDetailParams {
  fields?: string;
  include?: IncludeDeletedMode;
  includeRelations?: string;
  signal?: AbortSignal;
}

export interface DatabaseSchemaListParams {
  after?: string;
  before?: string;
  database: string;
  fields?: string;
  include?: IncludeDeletedMode;
  limit?: number;
  signal?: AbortSignal;
}

export interface DatabaseSchemaSearchParams {
  deleted?: boolean;
  from?: number;
  limit?: number;
  query?: string;
  queryFilter?: Record<string, unknown>;
  signal?: AbortSignal;
  trackTotalHits?: boolean;
}

export interface DatabaseSchemaDetailParams extends DatabaseDetailParams {}

export interface DatabaseSchemaAssetListParams {
  after?: string;
  before?: string;
  databaseSchema: string;
  fields?: string;
  include?: IncludeDeletedMode;
  limit?: number;
  signal?: AbortSignal;
}

export interface DatabaseSchemaAssetSearchParams {
  deleted?: boolean;
  from?: number;
  index: "table_search_index" | "stored_procedure_search_index";
  limit?: number;
  query?: string;
  queryFilter?: Record<string, unknown>;
  signal?: AbortSignal;
  trackTotalHits?: boolean;
}

export interface DatabaseDeleteParams {
  hardDelete?: boolean;
  recursive?: boolean;
}

export interface DataContractEntity {
  createdAt?: number;
  createdBy?: string;
  description?: string;
  displayName?: string;
  effectiveFrom?: string;
  effectiveUntil?: string;
  entity?: SettingsEntityReference;
  entityStatus?: string;
  fullyQualifiedName?: string;
  id?: string;
  inherited?: boolean;
  latestResult?: {
    resultId?: string;
    status?: string;
    timestamp?: number;
  };
  name?: string;
  odcsQualityRules?: DataContractQualityRule[];
  owners?: SettingsEntityReference[];
  qualityExpectations?: SettingsEntityReference[];
  reviewers?: SettingsEntityReference[];
  schema?: DataContractColumn[];
  security?: DataContractSecurity;
  semantics?: DataContractSemanticsRule[];
  sla?: DataContractSla;
  sourceUrl?: string;
  status?: string;
  termsOfUse?: string | { content?: string; inherited?: boolean };
  testSuite?: SettingsEntityReference;
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
  [key: string]: unknown;
}

export type DataContractEntityStatus =
  | "Approved"
  | "Archived"
  | "Deprecated"
  | "Draft"
  | "In Review"
  | "Rejected"
  | "Unprocessed";

export interface DataContractColumn {
  children?: DataContractColumn[];
  constraint?: string;
  dataType?: string;
  dataTypeDisplay?: string;
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  name: string;
  required?: boolean;
  tags?: SettingsTagLabel[];
}

export interface DataContractSemanticsRule {
  description?: string;
  enabled?: boolean;
  jsonTree?: string;
  name?: string;
  rule?: string;
}

export interface DataContractRowFilter {
  columnName?: string;
  values?: string[];
}

export interface DataContractPolicy {
  accessPolicy?: string;
  identities?: string[];
  rowFilters?: DataContractRowFilter[];
}

export interface DataContractSecurity {
  dataClassification?: string;
  policies?: DataContractPolicy[];
}

export interface DataContractSlaValue {
  unit?: string;
  value?: number;
}

export interface DataContractRefreshFrequency {
  interval?: number;
  unit?: string;
}

export interface DataContractRetention {
  period?: number;
  unit?: string;
}

export interface DataContractSla {
  availabilityTime?: string;
  columnName?: string;
  maxLatency?: DataContractSlaValue;
  refreshFrequency?: DataContractRefreshFrequency;
  retention?: DataContractRetention;
  timezone?: string;
}

export interface OdcsQualityRuleArguments {
  missingValues?: string[];
  pattern?: string;
  properties?: string[];
  validValues?: string[];
  [key: string]: unknown;
}

export interface DataContractQualityRule {
  arguments?: OdcsQualityRuleArguments;
  column?: string;
  description?: string;
  dimension?: string;
  engine?: string;
  id?: string;
  name?: string;
  query?: string;
  rule?: string;
  schedule?: string;
  scheduler?: string;
  severity?: string;
  type?: string;
}

export interface CreateDataContractRequest {
  description?: string;
  displayName?: string;
  effectiveFrom?: string;
  effectiveUntil?: string;
  entity: SettingsEntityReference;
  entityStatus?: DataContractEntityStatus | string;
  name: string;
  odcsQualityRules?: DataContractQualityRule[];
  owners?: SettingsEntityReference[];
  qualityExpectations?: SettingsEntityReference[];
  reviewers?: SettingsEntityReference[];
  schema?: DataContractColumn[];
  security?: DataContractSecurity;
  semantics?: DataContractSemanticsRule[];
  sla?: DataContractSla;
  sourceUrl?: string;
  termsOfUse?: string;
}

export interface DataContractSchemaValidation {
  duplicateFields?: string[];
  failed?: number;
  failedFields?: string[];
  passed?: number;
  total?: number;
  typeMismatchFields?: string[];
}

export interface DataContractValidationResult {
  constraintErrors?: string[];
  entityErrors?: string[];
  schemaValidation?: DataContractSchemaValidation;
  valid?: boolean;
}

export interface OdcsParseResult {
  hasMultipleObjects?: boolean;
  name?: string;
  schemaObjects?: string[];
  status?: string;
  version?: string;
}

export type DataContractImportMode = "merge" | "replace";

export interface DatabaseActivityParams {
  after?: string;
  entityFqn: string;
  entityType?: "database" | string;
  limit?: number;
  signal?: AbortSignal;
  taskStatus?: "Closed" | "Open" | string;
  type?: "Conversation" | "Task" | string;
}

export type DatabasePatchPayload = JsonPatchOperation[];
export type DatabaseCsvExportResponse = OpenMetadataCsvExportResponse;
export type DatabaseSchemaPatchPayload = JsonPatchOperation[];
export type DatabaseSchemaCsvExportResponse = OpenMetadataCsvExportResponse;
export type TablePatchPayload = JsonPatchOperation[];
export type DatabaseFeedCountResponse = FeedCountResponse;
export type DatabaseFeedListResponse = FeedListResponse;
export type DatabaseSchemaSearchResponse = SettingsSearchResponse<DatabaseSchemaEntity>;
export type TableSearchResponse = SettingsSearchResponse<TableEntity>;
export type StoredProcedureSearchResponse = SettingsSearchResponse<StoredProcedureEntity>;
export type DatabaseSchemaTableResult = SuccessExtra<DatabaseSchemaEntity[]>;
