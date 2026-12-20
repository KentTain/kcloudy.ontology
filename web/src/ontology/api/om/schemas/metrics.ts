import type { EntityReference, TagLabel } from "./explore";
import type { Metric } from "./ontology";

export type MetricGranularity =
  | "SECOND"
  | "MINUTE"
  | "HOUR"
  | "DAY"
  | "WEEK"
  | "MONTH"
  | "QUARTER"
  | "YEAR";

export type MetricType =
  | "COUNT"
  | "SUM"
  | "AVERAGE"
  | "MEDIAN"
  | "MIN"
  | "MAX"
  | "MODE"
  | "STANDARD_DEVIATION"
  | "VARIANCE"
  | "RATIO"
  | "PERCENTAGE"
  | "OTHER";

export type MetricLanguage = "SQL" | "Python" | "Java" | "JavaScript" | "External";

export type UnitOfMeasurement =
  | "COUNT"
  | "DOLLARS"
  | "EVENTS"
  | "REQUESTS"
  | "SIZE"
  | "TIMESTAMP"
  | "TRANSACTIONS"
  | "PERCENTAGE"
  | "OTHER";

export interface MetricExpression {
  code?: string;
  language?: MetricLanguage;
}

export interface CreateMetric {
  certification?: unknown;
  customUnitOfMeasurement?: string;
  description?: string;
  displayName?: string;
  domains?: EntityReference[] | string[];
  granularity?: MetricGranularity;
  metricExpression?: MetricExpression;
  metricType?: MetricType;
  name: string;
  owners?: EntityReference[];
  tags?: TagLabel[];
  unitOfMeasurement?: UnitOfMeasurement;
}

export type UpdateMetric = Partial<CreateMetric>;

export interface MetricListParams {
  after?: string;
  before?: string;
  fields?: string | string[];
  include?: "all" | "deleted" | "non-deleted" | string;
  limit?: number;
  offset?: number;
  page?: number;
  signal?: AbortSignal;
  size?: number;
}

export interface MetricListResult {
  items: Metric[];
  page: number;
  size: number;
  total: number;
}

export interface MetricListResponse {
  data?: Metric[];
  items?: Metric[];
  paging?: {
    after?: string;
    before?: string;
    limit?: number;
    offset?: number;
    total?: number;
  };
  total?: number;
}

export interface MetricDeleteOptions {
  hardDelete?: boolean;
  recursive?: boolean;
}

export type ThreadType = "Announcement" | "Conversation" | "Task" | "Chatbot";

export interface AnnouncementDetails {
  description?: string;
  endTime: number;
  startTime: number;
}

export interface FeedThread {
  about?: string;
  announcement?: AnnouncementDetails;
  announcementDetails?: AnnouncementDetails;
  createdBy?: string;
  id: string;
  message: string;
  postsCount?: number;
  threadTs?: number;
  type?: ThreadType;
  updatedAt?: number;
  updatedBy?: string;
}

export interface FeedPaging {
  after?: string;
  before?: string;
  limit?: number;
  offset?: number;
  total?: number;
}

export interface AnnouncementListResponse {
  data?: FeedThread[];
  items?: FeedThread[];
  paging?: FeedPaging;
  total?: number;
}

export interface AnnouncementListParams {
  after?: string;
  entityLink?: string;
  limit?: number;
  signal?: AbortSignal;
  type?: ThreadType;
}

export interface CreateAnnouncementThread {
  about: string;
  announcementDetails: AnnouncementDetails;
  message: string;
  type: "Announcement";
}

export type MetricAnnouncementListResponse = AnnouncementListResponse;
export type MetricAnnouncementListParams = AnnouncementListParams;
export type CreateMetricAnnouncement = CreateAnnouncementThread;

// ── appliedTo 资产挂接面（MetricResource 2.0.7 assets 族 + observability） ──

export interface MetricEntityRef {
  displayName?: string | null;
  fullyQualifiedName: string;
  id: string;
  name: string;
  type: string;
}

export type MetricAssetDirection = "upstream" | "downstream" | "unrelated";

export interface MetricAssetItem {
  affectsHealth: boolean;
  asset: MetricEntityRef;
  direction: MetricAssetDirection;
}

export interface MetricAssetListParams {
  direction?: MetricAssetDirection;
  entityType?: string;
  limit?: number;
  offset?: number;
  q?: string;
  signal?: AbortSignal;
}

export interface MetricAssetsResponse {
  assets?: MetricAssetItem[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export interface MetricObservabilityResponse {
  assets?: Array<{
    aborted: number;
    asset: MetricEntityRef;
    failed: number;
    health: string;
    latestRunTime?: number;
    passed: number;
    redacted: boolean;
    score?: number;
    total: number;
  }>;
  dimensions?: Array<{
    aborted: number;
    dimension: string;
    failed: number;
    passed: number;
    score: number;
    total: number;
  }>;
  evaluatedAssetCount?: number;
  evaluatedAt?: number;
  health: string;
  incidents?: Array<{
    asset: MetricEntityRef;
    id: string;
    severity?: string | null;
    status: string;
    testCase: MetricEntityRef;
    timestamp?: number | null;
  }>;
  latestRunTime?: number;
  linkedAssets?: Array<{
    affectsHealth: boolean;
    asset: MetricEntityRef;
    direction: MetricAssetDirection;
  }>;
  metric?: MetricEntityRef;
  partial: boolean;
  reasonCode: string;
  rollupReason: string;
  score?: number;
  sourceCoverage?: {
    coveragePercent: number;
    partial: boolean;
    restrictedTables: number;
    testedTables: number;
    upstreamTables: number;
    visibleTables: number;
  };
  statusCounts?: {
    aborted: number;
    failed: number;
    missing: number;
    passed: number;
    queued: number;
    terminal: number;
  };
  tests?: Array<{
    asset: MetricEntityRef;
    dimension: string;
    status: string | null;
    testCase: MetricEntityRef;
    timestamp?: number | null;
  }>;
  upstreamAssetCount?: number;
}

export interface AssetMetricsResponse {
  data?: MetricEntityRef[];
}
