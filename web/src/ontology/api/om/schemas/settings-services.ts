import type { JsonPatchOperation } from "./user";

export type SettingsServiceTab =
  | "api"
  | "databases"
  | "messaging"
  | "dashboards"
  | "pipelines"
  | "ml-models"
  | "storages"
  | "search"
  | "metadata"
  | "drives"
  | "security"
  | "data-observability";

export type ServiceCategory =
  | "apiServices"
  | "databaseServices"
  | "messagingServices"
  | "dashboardServices"
  | "pipelineServices"
  | "mlmodelServices"
  | "storageServices"
  | "searchServices"
  | "metadataServices"
  | "driveServices"
  | "securityServices";

export type IncludeDeletedMode = "non-deleted" | "deleted" | "all";

export interface SettingsEntityReference {
  deleted?: boolean;
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  id?: string;
  name?: string;
  type?: string;
}

export interface SettingsTagLabel {
  description?: string;
  displayName?: string;
  labelType?: string;
  name?: string;
  source?: string;
  state?: string;
  style?: Record<string, unknown>;
  tagFQN?: string;
}

export interface ServiceUsageSummary {
  dailyStats?: {
    count?: number;
    percentileRank?: number;
  };
  date?: string;
  monthlyStats?: {
    count?: number;
    percentileRank?: number;
  };
  weeklyStats?: {
    count?: number;
    percentileRank?: number;
  };
}

export interface DatabaseAssetCertification {
  appliedDate?: number;
  expiryDate?: number;
  tagLabel?: SettingsTagLabel;
}

export interface ServiceEntity {
  connection?: {
    config?: Record<string, unknown>;
  };
  dataProducts?: SettingsEntityReference[];
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: SettingsEntityReference[];
  followers?: SettingsEntityReference[];
  fullyQualifiedName?: string;
  href?: string;
  id?: string;
  name: string;
  owners?: SettingsEntityReference[];
  serviceType?: string;
  tags?: SettingsTagLabel[];
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
}

export interface ApiServiceConnectionConfig {
  apiCollectionFilterPattern?: FilterPattern;
  apiEndpointFilterPattern?: FilterPattern;
  docURL?: string;
  openAPISchemaConnection?: Record<string, unknown>;
  sslConfig?: Record<string, unknown>;
  supportsMetadataExtraction?: boolean;
  token?: string;
  type?: string;
  verifySSL?: string;
  [key: string]: unknown;
}

export interface ApiServiceEntity extends ServiceEntity {
  connection?: {
    config?: ApiServiceConnectionConfig;
  };
  serviceType?: "Rest" | "WEBHOOK" | string;
}

export interface FilterPattern {
  excludes?: string[];
  includes?: string[];
}

export interface ApiCollectionEntity {
  apiEndpoints?: SettingsEntityReference[];
  certification?: DatabaseAssetCertification | SettingsTagLabel;
  dataProducts?: SettingsEntityReference[];
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: SettingsEntityReference[];
  endpointURL?: string;
  fullyQualifiedName?: string;
  id: string;
  name: string;
  owners?: SettingsEntityReference[];
  service?: SettingsEntityReference;
  serviceType?: string;
  tags?: SettingsTagLabel[];
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
}

export interface ApiCollectionListResponse {
  data: ApiCollectionEntity[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export interface ServiceListResponse {
  data: ServiceEntity[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export interface CreateServicePayload {
  connection: {
    config: Record<string, unknown>;
  };
  description?: string;
  name: string;
  serviceType: string;
}

export interface SettingsSearchHit<T> {
  _id?: string;
  _index?: string;
  _score?: number;
  _source: T;
}

export interface SettingsSearchResponse<T> {
  aggregations?: Record<
    string,
    {
      buckets?: Array<{
        doc_count?: number;
        key: string;
      }>;
    }
  >;
  hits: {
    hits: Array<SettingsSearchHit<T>>;
    total?: number | { value?: number };
  };
}

export type PipelineType =
  | "application"
  | "autoClassification"
  | "dataInsight"
  | "elasticSearchReindex"
  | "metadata"
  | "usage"
  | "lineage"
  | "profiler"
  | "TestSuite"
  | "dbt"
  | "AutoClassification"
  | "Application";

export interface PipelineStatusItem {
  errors?: number;
  name?: string;
  records?: number;
  status?: string;
  timestamp?: number;
  warnings?: number;
}

export interface PipelineStepSummary {
  errors?: number;
  name?: string;
  records?: number;
  warnings?: number;
}

export interface PipelineRunStatus {
  endDate?: number;
  name?: string;
  pipelineState?: string;
  runId?: string;
  startDate?: number;
  status?: PipelineStepSummary[];
  timestamp?: number;
}

export interface PipelineStatus {
  endDate?: number;
  pipelineState?: string;
  runId?: string;
  startDate?: number;
  status?: PipelineStepSummary[];
  timestamp?: number;
}

export interface IngestionPipelineEntity {
  airflowConfig?: {
    concurrency?: number;
    email?: string;
    endDate?: number | string;
    maxActiveRuns?: number;
    pausePipeline?: boolean;
    pipelineCatchup?: boolean;
    pipelineTimezone?: string;
    retries?: number;
    retryDelay?: number;
    scheduleInterval?: string;
    startDate?: number | string;
    workflowDefaultView?: string;
    workflowDefaultViewOrientation?: string;
    workflowTimeout?: number;
  };
  deleted?: boolean;
  deployed?: boolean;
  /** 响应面恒为掩码占位 "******"（执行态读库内真值） */
  botPat?: string;
  description?: string;
  displayName?: string;
  enabled?: boolean;
  enableStreamableLogs?: boolean;
  fullyQualifiedName?: string;
  id?: string;
  loggerLevel?: "DEBUG" | "INFO" | "WARN" | "ERROR" | string;
  name: string;
  owners?: SettingsEntityReference[];
  pipelineStatuses?: PipelineStatus;
  pipelineType?: PipelineType | string;
  processingEngine?: Record<string, unknown>;
  raiseOnError?: boolean;
  service?: SettingsEntityReference;
  sourceConfig?: {
    config?: Record<string, unknown>;
  };
}

export interface CreateIngestionPipelinePayload {
  airflowConfig: {
    concurrency?: number;
    email?: string;
    endDate?: number | string;
    maxActiveRuns?: number;
    pausePipeline?: boolean;
    pipelineCatchup?: boolean;
    pipelineTimezone?: string;
    retries?: number;
    retryDelay?: number;
    scheduleInterval?: string;
    startDate?: number | string;
    workflowDefaultView?: string;
    workflowDefaultViewOrientation?: string;
    workflowTimeout?: number;
  };
  /** 代理执行凭证（IAM 服务账号 PAT，创建/更换时明文提交，响应掩码） */
  botPat?: string;
  description?: string;
  displayName?: string;
  domains?: string[];
  enableStreamableLogs?: boolean;
  loggerLevel?: "DEBUG" | "INFO" | "WARN" | "ERROR";
  name: string;
  owners?: SettingsEntityReference[];
  pipelineType: PipelineType | string;
  processingEngine?: Record<string, unknown>;
  raiseOnError?: boolean;
  service: {
    id: string;
    type: string;
  };
  sourceConfig: {
    config: Record<string, unknown>;
  };
}

export interface IngestionPipelineListResponse {
  data: IngestionPipelineEntity[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export interface PipelineServiceStatus {
  code?: string;
  message?: string;
  platform?: string;
  status?: string;
  successful?: boolean;
}

export interface PipelineRunHistoryResponse {
  data?: PipelineStatus[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export interface DatabaseAssetEntity {
  certification?: DatabaseAssetCertification | SettingsTagLabel;
  dataProducts?: SettingsEntityReference[];
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: SettingsEntityReference[];
  fullyQualifiedName?: string;
  id?: string;
  name: string;
  owners?: SettingsEntityReference[];
  service?: SettingsEntityReference;
  tags?: SettingsTagLabel[];
  usageSummary?: ServiceUsageSummary;
}

export interface DatabaseListResponse {
  data: DatabaseAssetEntity[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export type ServicePatchPayload = JsonPatchOperation[];

export type TestConnectionServiceType =
  | "Api"
  | "Dashboard"
  | "Database"
  | "Drive"
  | "Messaging"
  | "Metadata"
  | "MlModel"
  | "Pipeline"
  | "Search"
  | "Security"
  | "Storage";

export type WorkflowStatus = "Failed" | "Pending" | "Running" | "Successful" | string;

export type TestConnectionStatus = "Failed" | "Running" | "Successful" | string;

export interface TestConnectionStep {
  description?: string;
  mandatory?: boolean;
  name: string;
}

export interface TestConnectionStepResult {
  errorLog?: string;
  mandatory: boolean;
  message?: string;
  name: string;
  passed: boolean;
}

export interface TestConnectionResult {
  duration?: number;
  errorLog?: string;
  lastUpdatedAt?: number;
  message?: string;
  status?: TestConnectionStatus;
  steps?: TestConnectionStepResult[];
  success?: boolean;
}

export interface TestConnectionDefinition {
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  id?: string;
  name: string;
  steps: TestConnectionStep[];
}

export interface CreateTestConnectionWorkflowPayload {
  name: string;
  request: {
    connection: {
      config: Record<string, unknown>;
    };
    connectionType: string;
    ingestionRunner?: string;
    serviceName?: string;
    serviceType: TestConnectionServiceType;
  };
  workflowType: "TEST_CONNECTION";
}

export interface TestConnectionWorkflow {
  displayName?: string;
  fullyQualifiedName?: string;
  id: string;
  name: string;
  request?: CreateTestConnectionWorkflowPayload["request"];
  response?: TestConnectionResult;
  status?: WorkflowStatus;
  workflowType?: "TEST_CONNECTION" | string;
}
