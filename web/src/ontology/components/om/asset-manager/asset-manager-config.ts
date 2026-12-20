import {
  type MetadataAssetType,
  metadataAssetLabels,
  metadataAssetTypes,
} from "@/ontology/api/om/models/metadata-asset";
import type { AssetEntityConfig, AssetEntityType, AssetRecord } from "./asset-manager-types";

function assetRoute(path: string, asset: AssetRecord) {
  if (!asset.fullyQualifiedName) {
    return undefined;
  }

  return `${path}/${encodeURIComponent(asset.fullyQualifiedName)}`;
}

const metadataSearchIndexByType: Record<MetadataAssetType, string> = {
  apiCollection: "apiCollection",
  apiEndpoint: "apiEndpoint",
  chart: "chart",
  container: "container",
  dashboard: "dashboard",
  dashboardDataModel: "dashboardDataModel",
  database: "database",
  databaseSchema: "databaseSchema",
  dataProduct: "dataProduct",
  directory: "directory",
  domain: "domain",
  file: "file",
  glossaryTerm: "glossaryTerm",
  metric: "metric",
  mlmodel: "mlmodel",
  pipeline: "pipeline",
  query: "query",
  searchIndex: "searchIndex",
  spreadsheet: "spreadsheet",
  storedProcedure: "storedProcedure",
  table: "table",
  tableColumn: "tableColumn",
  tag: "tag",
  topic: "topic",
  worksheet: "worksheet",
};

const metadataIconByType: Record<MetadataAssetType, string> = {
  apiCollection: "ic-api-collection-default.svg",
  apiEndpoint: "ic-api-endpoint-default.svg",
  chart: "chart.svg",
  container: "ic-storage.svg",
  dashboard: "ic-dashboard.svg",
  dashboardDataModel: "dbt-model.svg",
  database: "ic-database.svg",
  databaseSchema: "ic-schema.svg",
  dataProduct: "ic-data-product.svg",
  directory: "ic-directory.svg",
  domain: "ic-domain.svg",
  file: "ic-file.svg",
  glossaryTerm: "book.svg",
  metric: "metric.svg",
  mlmodel: "ic-ml-model.svg",
  pipeline: "ic-pipeline.svg",
  query: "icon-query.png",
  searchIndex: "services.svg",
  spreadsheet: "ic-spreadsheet.svg",
  storedProcedure: "ic-stored-procedure.svg",
  table: "ic-table.svg",
  tableColumn: "ic-table.svg",
  tag: "book.svg",
  topic: "ic-topic.svg",
  worksheet: "ic-worksheet.svg",
};

const supportedDetailRoutes: Partial<Record<MetadataAssetType, AssetEntityConfig["detailRoute"]>> =
  {
    apiCollection: (asset) => assetRoute("/ontology/api-collection", asset),
    database: (asset) => assetRoute("/ontology/database", asset),
    databaseSchema: (asset) => assetRoute("/ontology/database-schema", asset),
    dataProduct: (asset) => assetRoute("/ontology/data-marketplace/data-product", asset),
    domain: (asset) => assetRoute("/ontology/data-marketplace/domains", asset),
    glossaryTerm: (asset) => assetRoute("/ontology/governance/glossary", asset),
    metric: (asset) => assetRoute("/ontology/governance/metrics", asset),
    pipeline: (asset) => assetRoute("/ontology/pipelines", asset),
    table: (asset) => assetRoute("/ontology/database-table", asset),
    tag: (asset) => assetRoute("/ontology/governance/categories", asset),
    topic: (asset) => assetRoute("/ontology/topics", asset),
  };

const metadataConfigs: AssetEntityConfig[] = metadataAssetTypes.map((type) => ({
  detailRoute: supportedDetailRoutes[type],
  editableFields: ["displayName"],
  entityType: type,
  icon: metadataIconByType[type],
  label: metadataAssetLabels[type],
  patchDisplayName: type !== "tableColumn",
  pluralLabel: metadataAssetLabels[type],
  readOnly: type === "tableColumn",
  searchIndex: metadataSearchIndexByType[type],
  supported: true,
}));

const serviceDefinitions: Array<[AssetEntityType, string, string, string]> = [
  ["databaseService", "databaseService", "数据源", "default-service-icon.svg"],
  ["messagingService", "messagingService", "消息服务", "default-service-icon.svg"],
  ["dashboardService", "dashboardService", "仪表盘服务", "default-service-icon.svg"],
  ["pipelineService", "pipelineService", "采集任务服务", "default-service-icon.svg"],
  ["mlmodelService", "mlModelService", "机器学习服务", "default-service-icon.svg"],
  ["mlModelService", "mlModelService", "机器学习服务", "default-service-icon.svg"],
  ["storageService", "storageService", "存储服务", "ic-storage.svg"],
  ["searchService", "searchService", "搜索服务", "default-service-icon.svg"],
  ["apiService", "apiService", "API 服务", "ic-api-service-default.svg"],
  ["driveService", "driveService", "Drive 服务", "ic-drive-service.svg"],
  ["metadataService", "metadataService", "元数据服务", "metadata-service.svg"],
  ["glossary", "glossary", "业务术语", "book.svg"],
];

const serviceConfigs: AssetEntityConfig[] = serviceDefinitions.map(
  ([entityType, searchIndex, label, icon]) => ({
    editableFields: [],
    entityType,
    icon,
    label,
    patchDisplayName: false,
    pluralLabel: label,
    readOnly: true,
    searchIndex,
    supported: false,
  })
);

export const assetEntityConfigs = [...metadataConfigs, ...serviceConfigs];

export const assetEntityConfigMap = Object.fromEntries(
  assetEntityConfigs.map((config) => [config.entityType, config])
) as Record<AssetEntityType, AssetEntityConfig>;

export const exploreAssetEntityTypes = metadataAssetTypes.filter(
  (type) => type !== "domain"
) as AssetEntityType[];

export const assetSelectionEntityTypes: AssetEntityType[] = [
  "table",
  "topic",
  "dashboard",
  "pipeline",
  "mlmodel",
  "container",
  "glossaryTerm",
  "storedProcedure",
  "dashboardDataModel",
  "database",
  "databaseSchema",
  "searchIndex",
  "databaseService",
  "messagingService",
  "dashboardService",
  "pipelineService",
  "mlmodelService",
  "storageService",
  "searchService",
  "apiService",
  "apiCollection",
  "apiEndpoint",
  "metric",
];

export const assetSortOptions = [
  { label: "最近更新", value: "updatedAt" },
  { label: "名称", value: "displayName.keyword" },
  { label: "热度", value: "totalVotes" },
  { label: "相关度", value: "_score" },
] as const;

export function getAssetEntityConfig(entityType: AssetEntityType) {
  return assetEntityConfigMap[entityType];
}
