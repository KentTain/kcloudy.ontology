import type { DataInsightCustomChartResult, DataInsightSystemChartParams } from "./data-insights";
import type {
  EntityReference,
  ExploreSearchParams,
  MetadataAsset,
  SearchBucket,
  SearchQueryFilter,
  SearchResponse,
} from "./explore";
import type { Kpi, KpiResult, KpiResultResponse } from "./kpi";

export type MyDataWidgetKey =
  | "KnowledgePanel.ActivityFeed"
  | "KnowledgePanel.DataAssets"
  | "KnowledgePanel.MyData"
  | "KnowledgePanel.KPI"
  | "KnowledgePanel.TotalAssets"
  | "KnowledgePanel.Following";

export interface MyDataWidgetConfig {
  h: number;
  i: MyDataWidgetKey;
  w: number;
  x: number;
  y: number;
}

export interface RecentlyViewedItem {
  displayName?: string;
  entityType: string;
  fqn?: string;
  fullyQualifiedName: string;
  href?: string;
  id?: string;
  name: string;
  serviceType?: string;
  timestamp?: number;
  updatedAt?: number;
}

export interface MyDataAssetSummary {
  displayName?: string;
  domains?: EntityReference[];
  entityType?: string;
  fullyQualifiedName?: string;
  id: string;
  name?: string;
  owners?: EntityReference[];
  serviceType?: string;
  updatedAt?: number;
}

export type ServiceTypeBucket = SearchBucket;

export interface FeedThreadSummary {
  about?: string;
  cardStyle?:
    | "assets"
    | "customProperties"
    | "default"
    | "description"
    | "domain"
    | "entityCreated"
    | "entityDeleted"
    | "entitySoftDeleted"
    | "logicalTestCaseAdded"
    | "owner"
    | "tags"
    | "testCaseResult"
    | string;
  createdBy?: string;
  /** 署名显示名（后端经 iam 批量解析，昵称/用户名；缺省回退 createdBy） */
  createdByName?: string | null;
  entityLink?: string;
  entityRef?: EntityReference;
  entityUrlLink?: string;
  feedInfo?: {
    entitySpecificInfo?: {
      entity?: {
        description?: string;
        displayName?: string;
        fullyQualifiedName?: string;
        name?: string;
      };
    };
    fieldName?: string;
  };
  fieldOperation?: "added" | "deleted" | "updated" | string;
  href?: string;
  id: string;
  message?: string;
  posts?: Array<{
    from?: string;
    id: string;
    message?: string;
    postTs?: number;
  }>;
  postsCount?: number;
  threadTs?: number;
  type?: string;
  updatedAt?: number;
}

export interface FeedListResponse {
  data?: FeedThreadSummary[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export interface FeedListParams {
  after?: string;
  filterType?:
    | "ALL"
    | "OWNER"
    | "MENTIONS"
    | "FOLLOWS"
    | "ASSIGNED_TO"
    | "ASSIGNED_BY"
    | "OWNER_OR_FOLLOWS";
  limit?: number;
  signal?: AbortSignal;
  taskStatus?: "Closed" | "Open" | string;
  type?: "Conversation" | "Announcement" | "Task" | string;
  userId?: string;
}

export interface EntityActivityParams {
  after?: string;
  entityFqn: string;
  entityType: string;
  limit?: number;
  signal?: AbortSignal;
  taskStatus?: "Closed" | "Open" | string;
  type?: "Conversation" | "Task" | string;
}

export type MyDataSearchParams = ExploreSearchParams;

export type MyDataSearchResponse = SearchResponse<MetadataAsset>;

export interface KpiListForHomeResponse {
  data?: Kpi[];
}

export interface MyDataKpiResult {
  kpi: Kpi;
  latest?: KpiResult;
  results: KpiResultResponse["results"];
}

export interface KpiChartPoint {
  day: number;
  [key: string]: number;
}

export interface KpiLatestResult {
  displayName?: string;
  kpiFqn: string;
  metricType?: "PERCENTAGE" | "NUMBER" | string;
  target?: number;
  value?: number;
}

export interface TotalAssetsChartRawItem {
  count: number;
  day: number;
  group: string;
}

export interface TotalAssetsByDate {
  day: number;
  dayLabel: string;
  total: number;
  values: Record<string, number>;
}

export type TotalDataAssetsChartResult = DataInsightCustomChartResult;

export type TotalDataAssetsChartParams = DataInsightSystemChartParams;

export type MyDataQueryFilter = SearchQueryFilter;
