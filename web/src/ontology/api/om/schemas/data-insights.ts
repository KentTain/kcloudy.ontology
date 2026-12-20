export type DataInsightTab = "data-assets" | "app-analytics" | "kpi";

export enum SystemChartType {
  DescriptionCoverage = "assets_with_description",
  PIICoverage = "assets_with_pii",
  TierCoverage = "assets_with_tier",
  OwnersCoverage = "assets_with_owners",
  HealthyDataAssets = "healthy_data_assets",
  TotalDataAssets = "total_data_assets",
  PercentageOfDataAssetWithDescription = "percentage_of_data_asset_with_description",
  PercentageOfDataAssetWithOwner = "percentage_of_data_asset_with_owner",
  PercentageOfServiceWithDescription = "percentage_of_service_with_description",
  PercentageOfServiceWithOwner = "percentage_of_service_with_owner",
  TotalDataAssetsByTier = "total_data_assets_by_tier",
  TotalDataAssetsSummaryCard = "total_data_assets_summary_card",
  DataAssetsWithDescriptionSummaryCard = "data_assets_with_description_summary_card",
  DataAssetsWithOwnerSummaryCard = "data_assets_with_owner_summary_card",
  TotalDataAssetsWithTierSummaryCard = "total_data_assets_with_tier_summary_card",
  NumberOfDataAssetWithDescription = "number_of_data_asset_with_description_kpi",
  NumberOfDataAssetWithOwner = "number_of_data_asset_with_owner_kpi",
}

export enum DataInsightChartType {
  MostViewedEntities = "MostViewedEntities",
  PageViewsByEntities = "PageViewsByEntities",
  DailyActiveUsers = "DailyActiveUsers",
  MostActiveUsers = "MostActiveUsers",
}

export enum DataReportIndex {
  WebAnalyticEntityViewReportDataIndex = "web_analytic_entity_view_report_data_index",
  WebAnalyticUserActivityReportDataIndex = "web_analytic_user_activity_report_data_index",
}

export interface DataInsightChartPoint {
  count: number;
  day: number;
  group?: string;
  metric?: string;
  term?: string;
}

export interface DataInsightCustomChartResult {
  results: DataInsightChartPoint[];
}

export interface DataInsightAggregateParams {
  dataInsightChartName: DataInsightChartType | string;
  dataReportIndex: DataReportIndex | string;
  endTs?: number;
  from?: number;
  queryFilter?: string;
  size?: number;
  startTs?: number;
  team?: string[];
  tier?: string[];
}

export interface DataInsightSystemChartParams {
  end: number;
  filter?: string;
  start: number;
}

export interface DataInsightAggregateRow {
  activeUsers?: number;
  avgSessionDuration?: number;
  entityFqn?: string;
  entityHref?: string;
  entityType?: string;
  lastSession?: number | string;
  owner?: string;
  pageViews?: number;
  sessions?: number;
  team?: string;
  timestamp?: number;
  userName?: string;
  [key: string]: unknown;
}

export interface DataInsightAggregateResult {
  data?: DataInsightAggregateRow[];
  results?: DataInsightAggregateRow[];
}

export interface InsightFilterOption {
  label: string;
  value: string;
}
