import {
  ActivityIcon,
  ArchiveIcon,
  BrainCircuitIcon,
  DatabaseIcon,
  FolderIcon,
  LayoutDashboardIcon,
  type LucideIcon,
  MessageSquareIcon,
  SearchIcon,
  ServerIcon,
  ShieldCheckIcon,
  WebhookIcon,
  WorkflowIcon,
} from "lucide-vue-next";

import type {
  OpenMetadataUser,
  PipelineType,
  ServiceCategory,
  SettingsServiceTab,
} from "@/ontology/api/om";
import { resolveOmPermissions } from "@/ontology/api/om/permissions-adapter";

export interface ServiceConnectorOption {
  beta?: boolean;
  description?: string;
  label: string;
  value: string;
}

export interface ServiceCategoryOption {
  description: string;
  entityType: string;
  icon: LucideIcon;
  label: string;
  openMetadataTab: string;
  searchIndex: string;
  serviceCategory?: ServiceCategory;
  tab: SettingsServiceTab;
  title: string;
}

export interface ServicePermissions {
  create: boolean;
  delete: boolean;
  deletePipelines: boolean;
  edit: boolean;
  editPipelines: boolean;
  view: boolean;
  viewDeleted: boolean;
  viewPipelines: boolean;
}

export const pipelineTypeOptions: Array<{
  label: string;
  value: PipelineType;
}> = [
  { label: "元数据", value: "metadata" },
  { label: "使用率", value: "usage" },
  { label: "血缘关系", value: "lineage" },
  { label: "分析器", value: "profiler" },
  { label: "检查组", value: "TestSuite" },
  { label: "dbt", value: "dbt" },
  { label: "自动分类", value: "autoClassification" as PipelineType },
  { label: "应用", value: "application" as PipelineType },
  { label: "数据洞察", value: "dataInsight" as PipelineType },
  {
    label: "Elasticsearch 重新索引",
    value: "elasticSearchReindex" as PipelineType,
  },
];

const pipelineTypeDisplayNameMap: Record<string, string> = {
  Application: "应用",
  AutoClassification: "自动分类",
  application: "应用",
  autoClassification: "自动分类",
  dataInsight: "数据洞察",
  dbt: "dbt",
  elasticSearchReindex: "Elasticsearch 重新索引",
  lineage: "血缘关系",
  metadata: "元数据",
  profiler: "分析器",
  TestSuite: "检查组",
  usage: "使用率",
};

const pipelineDisplayNameAliasMap: Record<string, string> = {
  application: "应用",
  "auto classification": "自动分类",
  autoclassification: "自动分类",
  "data insight": "数据洞察",
  datainsight: "数据洞察",
  dbt: "dbt",
  "elastic search reindex": "Elasticsearch 重新索引",
  "elasticsearch reindex": "Elasticsearch 重新索引",
  elasticsearchreindex: "Elasticsearch 重新索引",
  lineage: "血缘关系",
  metadata: "元数据",
  profiler: "分析器",
  "test suite": "检查组",
  testsuite: "检查组",
  usage: "使用率",
};

export const serviceCategoryOptions: ServiceCategoryOption[] = [
  {
    description: "从最流行的 API 服务中提取元数据。",
    entityType: "apiService",
    icon: WebhookIcon,
    label: "APIs",
    openMetadataTab: "apiServices",
    searchIndex: "api_service_search_index",
    serviceCategory: "apiServices",
    tab: "api",
    title: "API 服务",
  },
  {
    description: "从数据源中提取库、schema、表、列和查询相关元数据。",
    entityType: "databaseService",
    icon: DatabaseIcon,
    label: "数据库",
    openMetadataTab: "databases",
    searchIndex: "database_service_search_index",
    serviceCategory: "databaseServices",
    tab: "databases",
    title: "数据源",
  },
  {
    description: "从消息队列服务中提取 topic、schema 和 broker 元数据。",
    entityType: "messagingService",
    icon: MessageSquareIcon,
    label: "消息队列",
    openMetadataTab: "messaging",
    searchIndex: "messaging_service_search_index",
    serviceCategory: "messagingServices",
    tab: "messaging",
    title: "消息服务",
  },
  {
    description: "从仪表板工具中提取 dashboard、chart 和数据模型元数据。",
    entityType: "dashboardService",
    icon: LayoutDashboardIcon,
    label: "仪表板",
    openMetadataTab: "dashboards",
    searchIndex: "dashboard_service_search_index",
    serviceCategory: "dashboardServices",
    tab: "dashboards",
    title: "仪表板服务",
  },
  {
    description: "从工作流编排系统中提取 pipeline、task 和运行元数据。",
    entityType: "pipelineService",
    icon: WorkflowIcon,
    label: "工作流",
    openMetadataTab: "pipelines",
    searchIndex: "pipeline_service_search_index",
    serviceCategory: "pipelineServices",
    tab: "pipelines",
    title: "工作流服务",
  },
  {
    description: "从机器学习平台中提取模型、实验和训练相关元数据。",
    entityType: "mlmodelService",
    icon: BrainCircuitIcon,
    label: "机器学习模型",
    openMetadataTab: "mlmodels",
    searchIndex: "mlmodel_service_search_index",
    serviceCategory: "mlmodelServices",
    tab: "ml-models",
    title: "机器学习模型服务",
  },
  {
    description: "从对象存储和数据湖中提取容器、文件和分区元数据。",
    entityType: "storageService",
    icon: ArchiveIcon,
    label: "存储",
    openMetadataTab: "storages",
    searchIndex: "storage_service_search_index",
    serviceCategory: "storageServices",
    tab: "storages",
    title: "存储服务",
  },
  {
    description: "从搜索引擎中提取索引、字段和索引配置元数据。",
    entityType: "searchService",
    icon: SearchIcon,
    label: "搜索",
    openMetadataTab: "search",
    searchIndex: "search_service_search_index",
    serviceCategory: "searchServices",
    tab: "search",
    title: "搜索服务",
  },
  {
    description: "从外部元数据平台同步服务和资产元数据。",
    entityType: "metadataService",
    icon: ServerIcon,
    label: "元数据",
    openMetadataTab: "metadata",
    searchIndex: "metadata_service_search_index",
    serviceCategory: "metadataServices",
    tab: "metadata",
    title: "元数据服务",
  },
  {
    description: "从驱动器和协作文件系统中提取目录、文件和表格元数据。",
    entityType: "driveService",
    icon: FolderIcon,
    label: "驱动器",
    openMetadataTab: "drives",
    searchIndex: "drive_service_search_index",
    serviceCategory: "driveServices",
    tab: "drives",
    title: "驱动器服务",
  },
  {
    description: "从安全服务中提取策略和权限相关元数据。",
    entityType: "securityService",
    icon: ShieldCheckIcon,
    label: "安全",
    openMetadataTab: "security",
    searchIndex: "security_service_search_index",
    serviceCategory: "securityServices",
    tab: "security",
    title: "安全服务",
  },
  {
    description: "查看数据质量测试集相关的采集任务和运行状态。",
    entityType: "testSuite",
    icon: ActivityIcon,
    label: "数据观测",
    openMetadataTab: "dataObservability",
    searchIndex: "test_suite_search_index",
    tab: "data-observability",
    title: "数据观测采集任务",
  },
];

export const serviceConnectorOptions: Record<ServiceCategory, ServiceConnectorOption[]> = {
  apiServices: [{ label: "Rest", value: "Rest" }],
  dashboardServices: [
    { label: "Domo Dashboard", value: "DomoDashboard" },
    { beta: true, label: "Grafana", value: "Grafana" },
    { beta: true, label: "Hex", value: "Hex" },
    { label: "Lightdash", value: "Lightdash" },
    { label: "Looker", value: "Looker" },
    { label: "Metabase", value: "Metabase" },
    { label: "Micro Strategy", value: "MicroStrategy" },
    { label: "Mode", value: "Mode" },
    { label: "PowerBI", value: "PowerBI" },
    { label: "QlikCloud", value: "QlikCloud" },
    { label: "QlikSense", value: "QlikSense" },
    { label: "QuickSight", value: "QuickSight" },
    { label: "Redash", value: "Redash" },
    { label: "Sigma", value: "Sigma" },
    { label: "Ssrs", value: "Ssrs" },
    { label: "Superset", value: "Superset" },
    { label: "Tableau", value: "Tableau" },
    { label: "Custom Dashboard", value: "CustomDashboard" },
  ],
  databaseServices: [
    { label: "Athena", value: "Athena" },
    { label: "AzureSQL", value: "AzureSQL" },
    { label: "BigQuery", value: "BigQuery" },
    { label: "BigTable", value: "BigTable" },
    { beta: true, label: "BurstIQ", value: "BurstIQ" },
    { beta: true, label: "Cassandra", value: "Cassandra" },
    { label: "ClickHouse", value: "Clickhouse" },
    { beta: true, label: "Cockroach", value: "Cockroach" },
    { label: "Couchbase", value: "Couchbase" },
    { label: "Databricks", value: "Databricks" },
    { label: "Datalake", value: "Datalake" },
    { label: "Db2", value: "Db2" },
    { label: "DeltaLake", value: "DeltaLake" },
    { label: "Domo Database", value: "DomoDatabase" },
    { label: "Doris", value: "Doris" },
    { label: "Druid", value: "Druid" },
    { label: "DynamoDB", value: "DynamoDB" },
    { label: "Exasol", value: "Exasol" },
    { label: "Glue", value: "Glue" },
    { label: "Greenplum", value: "Greenplum" },
    { label: "Hive", value: "Hive" },
    { label: "Impala", value: "Impala" },
    { label: "Iomete", value: "Iomete" },
    { label: "MariaDB", value: "MariaDB" },
    { label: "MongoDB", value: "MongoDB" },
    { label: "MSSQL", value: "Mssql" },
    { label: "MySQL", value: "Mysql" },
    { label: "Oracle", value: "Oracle" },
    { label: "PinotDB", value: "PinotDB" },
    { label: "PostgreSQL", value: "Postgres" },
    { label: "Presto", value: "Presto" },
    { beta: true, label: "QuestDB", value: "QuestDB" },
    { label: "Redshift", value: "Redshift" },
    { label: "Salesforce", value: "Salesforce" },
    { label: "SAP ERP", value: "SapErp" },
    { label: "SAP HANA", value: "SapHana" },
    { label: "SAS", value: "SAS" },
    { label: "SingleStore", value: "SingleStore" },
    { label: "Snowflake", value: "Snowflake" },
    { label: "SQLite", value: "SQLite" },
    { beta: true, label: "StarRocks", value: "StarRocks" },
    { label: "Teradata", value: "Teradata" },
    { beta: true, label: "Timescale", value: "Timescale" },
    { label: "Trino", value: "Trino" },
    { label: "Unity Catalog", value: "UnityCatalog" },
    { label: "Vertica", value: "Vertica" },
    { label: "Custom Database", value: "CustomDatabase" },
  ],
  driveServices: [
    { beta: true, label: "Google Drive", value: "GoogleDrive" },
    { beta: true, label: "SFTP", value: "Sftp" },
    { label: "Custom Drive", value: "CustomDrive" },
  ],
  messagingServices: [
    { label: "Kafka", value: "Kafka" },
    { label: "Redpanda", value: "Redpanda" },
    { label: "Kinesis", value: "Kinesis" },
    { label: "PubSub", value: "PubSub" },
    { label: "Custom Messaging", value: "CustomMessaging" },
  ],
  metadataServices: [
    { beta: true, label: "Alation Sink", value: "AlationSink" },
    { label: "Amundsen", value: "Amundsen" },
    { label: "Atlas", value: "Atlas" },
  ],
  mlmodelServices: [
    { label: "Mlflow", value: "Mlflow" },
    { label: "SageMaker", value: "SageMaker" },
    { label: "Custom ML Model", value: "CustomMlModel" },
  ],
  pipelineServices: [
    { label: "Airbyte", value: "Airbyte" },
    { label: "Airflow", value: "Airflow" },
    { label: "Dagster", value: "Dagster" },
    { label: "Databricks Pipeline", value: "DatabricksPipeline" },
    { label: "DBT Cloud", value: "DBTCloud" },
    { label: "Domo Pipeline", value: "DomoPipeline" },
    { label: "Fivetran", value: "Fivetran" },
    { label: "Flink", value: "Flink" },
    { label: "Glue Pipeline", value: "GluePipeline" },
    { label: "Kafka Connect", value: "KafkaConnect" },
    { label: "KinesisFirehose", value: "KinesisFirehose" },
    { label: "Nifi", value: "Nifi" },
    { beta: true, label: "OpenLineage", value: "OpenLineage" },
    { label: "Spline", value: "Spline" },
    { label: "Custom Pipeline", value: "CustomPipeline" },
  ],
  searchServices: [
    { label: "Elasticsearch", value: "ElasticSearch" },
    { beta: true, label: "OpenSearch", value: "OpenSearch" },
    { label: "Custom Search", value: "CustomSearch" },
  ],
  securityServices: [],
  storageServices: [
    { label: "S3", value: "S3" },
    { label: "GCS", value: "GCS" },
    { label: "Custom Storage", value: "CustomStorage" },
  ],
};

export interface ConnectionFieldDefinition {
  help?: string;
  key: string;
  label: string;
  placeholder?: string;
  required?: boolean;
  secret?: boolean;
  type?: "text" | "password" | "textarea";
}

const sharedHostFields: ConnectionFieldDefinition[] = [
  {
    help: "例如 localhost:3306、https://service.company.com 或 JDBC host。",
    key: "hostPort",
    label: "Host / Port",
    placeholder: "host:port",
    required: true,
  },
  { key: "username", label: "用户名", placeholder: "username" },
  { key: "password", label: "密码", placeholder: "password", secret: true },
];

export function getConnectionFields(
  serviceCategory: ServiceCategory,
  serviceType: string
): ConnectionFieldDefinition[] {
  if (serviceType.startsWith("Custom")) {
    return [
      {
        key: "connectionOptions",
        label: "连接参数",
        placeholder: "以 JSON 或 key=value 方式描述连接参数",
        type: "textarea",
      },
    ];
  }

  switch (serviceCategory) {
    case "databaseServices":
      return [...sharedHostFields, { key: "databaseName", label: "数据库", placeholder: "可选" }];
    case "messagingServices":
      return [
        {
          key: "bootstrapServers",
          label: "Bootstrap Servers",
          placeholder: "broker-1:9092,broker-2:9092",
          required: true,
        },
        { key: "schemaRegistryURL", label: "Schema Registry URL" },
      ];
    case "dashboardServices":
    case "pipelineServices":
    case "searchServices":
    case "apiServices":
    case "driveServices":
      return sharedHostFields;
    case "mlmodelServices":
      return [
        { key: "trackingUri", label: "Tracking URI", required: true },
        { key: "registryUri", label: "Registry URI" },
      ];
    case "storageServices":
      return [
        { key: "bucketName", label: "Bucket / Container", required: true },
        { key: "prefix", label: "Prefix" },
        { key: "awsConfig", label: "认证配置", type: "textarea" },
      ];
    case "metadataServices":
      return [
        { key: "hostPort", label: "服务地址", required: true },
        { key: "apiKey", label: "API Key", secret: true },
      ];
    default:
      return [];
  }
}

export interface FilterFieldDefinition {
  excludeKey: string;
  includeKey: string;
  label: string;
}

export function getFilterFields(serviceCategory: ServiceCategory): FilterFieldDefinition[] {
  switch (serviceCategory) {
    case "databaseServices":
      return [
        {
          excludeKey: "databaseFilterPattern.excludes",
          includeKey: "databaseFilterPattern.includes",
          label: "Database",
        },
        {
          excludeKey: "schemaFilterPattern.excludes",
          includeKey: "schemaFilterPattern.includes",
          label: "Schema",
        },
        {
          excludeKey: "tableFilterPattern.excludes",
          includeKey: "tableFilterPattern.includes",
          label: "Table",
        },
        {
          excludeKey: "storedProcedureFilterPattern.excludes",
          includeKey: "storedProcedureFilterPattern.includes",
          label: "Stored Procedure",
        },
      ];
    case "messagingServices":
      return [
        {
          excludeKey: "topicFilterPattern.excludes",
          includeKey: "topicFilterPattern.includes",
          label: "Topic",
        },
      ];
    case "dashboardServices":
      return [
        {
          excludeKey: "dashboardFilterPattern.excludes",
          includeKey: "dashboardFilterPattern.includes",
          label: "Dashboard",
        },
        {
          excludeKey: "chartFilterPattern.excludes",
          includeKey: "chartFilterPattern.includes",
          label: "Chart",
        },
      ];
    case "apiServices":
      return [
        {
          excludeKey: "apiCollectionFilterPattern.excludes",
          includeKey: "apiCollectionFilterPattern.includes",
          label: "API Collection",
        },
        {
          excludeKey: "apiEndpointFilterPattern.excludes",
          includeKey: "apiEndpointFilterPattern.includes",
          label: "API Endpoint",
        },
      ];
    case "pipelineServices":
      return [
        {
          excludeKey: "pipelineFilterPattern.excludes",
          includeKey: "pipelineFilterPattern.includes",
          label: "Pipeline",
        },
      ];
    case "storageServices":
      return [
        {
          excludeKey: "containerFilterPattern.excludes",
          includeKey: "containerFilterPattern.includes",
          label: "Container",
        },
      ];
    case "driveServices":
      return [
        {
          excludeKey: "directoryFilterPattern.excludes",
          includeKey: "directoryFilterPattern.includes",
          label: "Directory",
        },
        {
          excludeKey: "fileFilterPattern.excludes",
          includeKey: "fileFilterPattern.includes",
          label: "File",
        },
      ];
    default:
      return [];
  }
}

export function getServiceCategoryOption(value: SettingsServiceTab | ServiceCategory) {
  return serviceCategoryOptions.find(
    (option) => option.tab === value || option.serviceCategory === value
  );
}

export function serviceCategoryFromTab(tab: SettingsServiceTab) {
  return getServiceCategoryOption(tab)?.serviceCategory;
}

export function serviceTypeOptions(serviceCategory?: ServiceCategory) {
  return serviceCategory ? serviceConnectorOptions[serviceCategory] : [];
}

export function pipelineServiceTypeForTab(tab: SettingsServiceTab) {
  const option = getServiceCategoryOption(tab);
  return tab === "data-observability" ? "testSuite" : option?.entityType;
}

export function resolveServicePermissions(user?: OpenMetadataUser): ServicePermissions {
  const authenticated = Boolean(user);
  // OM admin 投影恒 false（D1）：管理按钮显隐走资源级 write 码（meta:service:write，批 C5 改码）
  const writable = resolveOmPermissions("messagingService").edit;

  return {
    create: writable,
    delete: writable,
    deletePipelines: writable,
    edit: writable,
    editPipelines: writable,
    view: authenticated,
    viewDeleted: writable,
    viewPipelines: writable,
  };
}

export function serviceDisplayName(entity: {
  displayName?: string;
  fullyQualifiedName?: string;
  name?: string;
}) {
  return entity.displayName || entity.name || entity.fullyQualifiedName || "-";
}

export function pipelineTypeDisplayName(pipelineType?: string) {
  return pipelineType ? (pipelineTypeDisplayNameMap[pipelineType] ?? pipelineType) : "-";
}

export function ingestionPipelineDisplayName(entity: {
  displayName?: string;
  fullyQualifiedName?: string;
  name?: string;
  pipelineType?: string;
}) {
  const name = serviceDisplayName(entity);
  const normalizedName = normalizePipelineDisplayName(name);
  const translatedName = pipelineDisplayNameAliasMap[normalizedName];

  if (translatedName) {
    return translatedName;
  }

  return name;
}

export function serviceSubtitle(entity: {
  displayName?: string;
  fullyQualifiedName?: string;
  name?: string;
}) {
  const title = serviceDisplayName(entity);
  const subtitle = entity.fullyQualifiedName || entity.name;

  return subtitle && subtitle !== title ? subtitle : "";
}

export function ownerNames(owners?: Array<{ displayName?: string; name?: string }>) {
  return owners
    ?.map((owner) => owner.displayName || owner.name)
    .filter(Boolean)
    .join(", ");
}

function normalizePipelineDisplayName(value: string) {
  return value
    .trim()
    .replaceAll(/[_-]+/g, " ")
    .replaceAll(/([a-z])([A-Z])/g, "$1 $2")
    .replaceAll(/\s+/g, " ")
    .toLowerCase();
}

export function buildServiceQueryFilter(searchTerm: string, serviceTypes: string[]) {
  const must: object[] = [];
  const trimmed = searchTerm.trim();

  if (trimmed) {
    const escapedTerm = trimmed.replaceAll(/[*?\\]/g, String.raw`\$&`);
    must.push({
      bool: {
        minimum_should_match: 1,
        should: [
          { wildcard: { "name.keyword": `*${escapedTerm}*` } },
          { wildcard: { "displayName.keyword": `*${escapedTerm}*` } },
        ],
      },
    });
  }

  if (serviceTypes.length) {
    must.push({
      bool: {
        minimum_should_match: 1,
        should: serviceTypes.map((type) => ({ term: { serviceType: type } })),
      },
    });
  }

  return must.length ? { query: { bool: { must } } } : undefined;
}

export function entityNameIsValid(name: string) {
  return /^[A-Za-z_][A-Za-z0-9_.-]*$/.test(name);
}
