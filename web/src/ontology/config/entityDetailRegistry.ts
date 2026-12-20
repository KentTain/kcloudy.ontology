/**
 * 实体详情 tab 注册表（配置驱动通用详情模板页）
 *
 * entityType → collection path / 权限码映射；模板页按此装配 tab 集
 * （概览/标签/术语/血缘/版本 + 数据面扩展）。table 自 C2 起进注册表
 * （D7：专属 TableDetailPage 退役，旧路由 redirect 兼容）。
 */

export type EntityTabKey =
  | "overview"
  | "tags"
  | "terms"
  | "lineage"
  | "versions"
  | "columns"
  | "sampleData"
  | "profiler"
  | "queries"
  | "joins"
  | "customMetric"
  | "contract"
  | "testCases"
  | "suiteExecutions"
  | "activityFeed"
  | "customProperties"
  | "observability"
  | "connection"
  | "assets"
  | "ingestion"
  | "insights";

/** 数据源服务实体类型（C9 起八类；服务详情系四 tab 的 enabledFor 共用面） */
export const SERVICE_ENTITY_TYPES: readonly string[] = [
  "databaseService",
  "dashboardService",
  "apiService",
  "messagingService",
  "pipelineService",
  "storageService",
  "mlmodelService",
  "searchService",
];

export interface EntityTabConfig {
  key: EntityTabKey;
  label: string;
  /**
   * 启用该 tab 的实体类型（OM 语义；缺省 = 全类型可用）。
   * sampleData 四类存储资产、profiler 仅 table/databaseSchema、
   * joins/customMetric 仅 table、queries 关联分析类资产。
   */
  enabledFor?: string[];
  /** tab 级权限码（缺省 = 仅受详情路由 readPermission 门控） */
  permission?: string;
}

export interface EntityDetailConfig {
  /** 后端 entity_type（OM camelCase） */
  entityType: string;
  /** API collection path（工厂挂载复数路径） */
  collection: string;
  label: string;
  /** iam 读取权限码（路由守卫与入口可见性共用） */
  readPermission: string;
}

export const ENTITY_DETAIL_TABS: EntityTabConfig[] = [
  { key: "overview", label: "概览" },
  { key: "tags", label: "标签" },
  { key: "terms", label: "术语" },
  { key: "columns", label: "列定义", enabledFor: ["table"] },
  {
    key: "sampleData",
    label: "样本数据",
    enabledFor: ["table", "topic", "container", "searchIndex"],
  },
  { key: "profiler", label: "画像", enabledFor: ["table", "databaseSchema"] },
  { key: "queries", label: "查询", enabledFor: ["table", "dashboard", "dashboardDataModel"] },
  { key: "joins", label: "连接", enabledFor: ["table"] },
  { key: "customMetric", label: "自定义指标", enabledFor: ["table"] },
  {
    key: "contract",
    label: "契约",
    enabledFor: ["table", "dataProduct"],
    permission: "ontology:datacontract:read",
  },
  { key: "testCases", label: "检查项", enabledFor: ["testSuite"] },
  { key: "suiteExecutions", label: "执行历史", enabledFor: ["testSuite"] },
  { key: "observability", label: "可观测", enabledFor: ["table", "databaseSchema"] },
  // 服务详情系四 tab（D3-D6）：connection 全服务；assets/ingestion/insights 同为全服务
  { key: "connection", label: "连接配置", enabledFor: [...SERVICE_ENTITY_TYPES] },
  { key: "assets", label: "资产", enabledFor: [...SERVICE_ENTITY_TYPES] },
  { key: "ingestion", label: "采集任务", enabledFor: [...SERVICE_ENTITY_TYPES] },
  { key: "insights", label: "洞察", enabledFor: [...SERVICE_ENTITY_TYPES] },
  { key: "activityFeed", label: "动态" },
  {
    key: "customProperties",
    label: "自定义属性",
    enabledFor: [
      "table",
      "database",
      "databaseSchema",
      "dashboard",
      "apiCollection",
      "apiEndpoint",
      "topic",
      "pipeline",
      "mlmodel",
      "container",
      "storedProcedure",
      "query",
      "dashboardDataModel",
      "searchIndex",
      "chart",
    ],
  },
  { key: "lineage", label: "血缘" },
  { key: "versions", label: "版本" },
];

/** 按实体类型过滤可见 tab（enabledFor 缺省 = 全类型） */
export function getTabsForEntityType(entityType: string): EntityTabConfig[] {
  return ENTITY_DETAIL_TABS.filter((tab) => !tab.enabledFor || tab.enabledFor.includes(entityType));
}

const ENTRIES: EntityDetailConfig[] = [
  // 表资产（D7：双轨收口进通用注册表，资产权限族）
  {
    entityType: "table",
    collection: "tables",
    label: "数据表",
    readPermission: "ontology:asset:read",
  },
  // v2 九类资产（独立权限码，与后端 PermissionDef 对齐）
  {
    entityType: "topic",
    collection: "topics",
    label: "主题",
    readPermission: "ontology:topic:read",
  },
  {
    entityType: "pipeline",
    collection: "pipelines",
    label: "数据采集任务",
    readPermission: "ontology:data-pipeline:read",
  },
  {
    entityType: "mlmodel",
    collection: "mlmodels",
    label: "机器学习模型",
    readPermission: "ontology:mlmodel:read",
  },
  {
    entityType: "container",
    collection: "containers",
    label: "存储容器",
    readPermission: "ontology:container:read",
  },
  {
    entityType: "storedProcedure",
    collection: "storedProcedures",
    label: "存储过程",
    readPermission: "ontology:stored-procedure:read",
  },
  {
    entityType: "query",
    collection: "queries",
    label: "查询",
    readPermission: "ontology:query:read",
  },
  {
    entityType: "dashboardDataModel",
    collection: "dashboardDataModels",
    label: "看板数据模型",
    readPermission: "ontology:dashboard-data-model:read",
  },
  {
    entityType: "searchIndex",
    collection: "searchIndexes",
    label: "搜索索引",
    readPermission: "ontology:search-index:read",
  },
  {
    entityType: "chart",
    collection: "charts",
    label: "图表",
    readPermission: "ontology:chart:read",
  },
  // P3-B Drive 族四类（document 收编资产，独立权限码族）
  {
    entityType: "file",
    collection: "files",
    label: "目录文件",
    readPermission: "ontology:file:read",
  },
  {
    entityType: "directory",
    collection: "directories",
    label: "目录",
    readPermission: "ontology:directory:read",
  },
  {
    entityType: "spreadsheet",
    collection: "spreadsheets",
    label: "电子表格",
    readPermission: "ontology:spreadsheet:read",
  },
  {
    entityType: "worksheet",
    collection: "worksheets",
    label: "工作表",
    readPermission: "ontology:worksheet:read",
  },
  // C8：dataProduct 进详情注册表（contract tab 生效前提，与 DomainsPage 列表共用权限族）
  {
    entityType: "dataProduct",
    collection: "dataProducts",
    label: "数据产品",
    readPermission: "ontology:dataproduct:read",
  },
  // C8：testSuite 进详情注册表（质量两 tab 载体，权限族与 QualityPage 一致）
  {
    entityType: "testSuite",
    collection: "testSuites",
    label: "检查组",
    readPermission: "ontology:quality:read",
  },
  // 治理族：glossaryTerm/glossary 进详情注册表（术语审批 GlossaryApproval 的
  // 「发起请求」入口挂实体详情页；此前未注册导致术语实体详情 404、审批无法发起）
  {
    entityType: "glossaryTerm",
    collection: "glossaryTerms",
    label: "术语",
    readPermission: "ontology:term:read",
  },
  {
    entityType: "glossary",
    collection: "glossaries",
    label: "术语表",
    readPermission: "ontology:glossary:read",
  },
  // 既有资产五类
  {
    entityType: "database",
    collection: "databases",
    label: "数据库",
    readPermission: "ontology:asset:read",
  },
  {
    entityType: "databaseSchema",
    collection: "databaseSchemas",
    label: "Schema",
    readPermission: "ontology:asset:read",
  },
  {
    entityType: "dashboard",
    collection: "dashboards",
    label: "看板",
    readPermission: "ontology:asset:read",
  },
  {
    entityType: "apiCollection",
    collection: "apiCollections",
    label: "API 集合",
    readPermission: "ontology:asset:read",
  },
  {
    entityType: "apiEndpoint",
    collection: "apiEndpoints",
    label: "API 端点",
    readPermission: "ontology:asset:read",
  },
  // 数据源服务（C9 起八类；D3：服务详情走通用注册表路由，权限码与后端 service 权限族对齐）
  {
    entityType: "databaseService",
    collection: "databaseServices",
    label: "数据源",
    readPermission: "meta:service:read",
  },
  {
    entityType: "dashboardService",
    collection: "dashboardServices",
    label: "看板服务",
    readPermission: "meta:service:read",
  },
  {
    entityType: "apiService",
    collection: "apiServices",
    label: "API 服务",
    readPermission: "meta:service:read",
  },
  {
    entityType: "messagingService",
    collection: "messagingServices",
    label: "消息服务",
    readPermission: "meta:service:read",
  },
  {
    entityType: "pipelineService",
    collection: "pipelineServices",
    label: "采集任务服务",
    readPermission: "meta:service:read",
  },
  {
    entityType: "storageService",
    collection: "storageServices",
    label: "存储服务",
    readPermission: "meta:service:read",
  },
  {
    entityType: "mlmodelService",
    collection: "mlmodelServices",
    label: "机器学习服务",
    readPermission: "meta:service:read",
  },
  {
    entityType: "searchService",
    collection: "searchServices",
    label: "搜索服务",
    readPermission: "meta:service:read",
  },
];

export const ENTITY_DETAIL_REGISTRY: Record<string, EntityDetailConfig> = Object.fromEntries(
  ENTRIES.map((entry) => [entry.entityType, entry])
);

export function getEntityDetailConfig(entityType: string): EntityDetailConfig | null {
  return ENTITY_DETAIL_REGISTRY[entityType] ?? null;
}

/**
 * 前端实体 csv 能力映射（C2 D11）：与后端 entities.py 的 capabilities 声明
 * 对齐——DEFAULT 集不含 csv，仅显式含 csv 的类型列出（query 为
 * QUERY_ONLY_BULK 例外；tag/域族/测试族/告警族均无 csv）。错配时后端
 * 404 fail-visible，此处随 entities.py 演进同步维护。
 */
export const CSV_CAPABLE_ENTITY_TYPES: ReadonlySet<string> = new Set([
  // 治理族：ALL 或 NO_SOCIAL_WITH_CSV
  "glossary",
  "glossaryTerm",
  "classification",
  "metric",
  // 数据源服务：ALL_CAPABILITIES（C9 起八类）
  "databaseService",
  "dashboardService",
  "apiService",
  "messagingService",
  "pipelineService",
  "storageService",
  "mlmodelService",
  "searchService",
  // v2 资产族：ALL_CAPABILITIES（query 除外）
  "topic",
  "pipeline",
  "mlmodel",
  "container",
  "storedProcedure",
  "dashboardDataModel",
  "searchIndex",
  "chart",
  // P3-B Drive 族：后端 v2 ALL_CAPABILITIES（含 csv）
  "file",
  "directory",
  "spreadsheet",
  "worksheet",
]);

/** 实体是否启用 csv 导入导出能力（列表页入口渲染门控） */
export function supportsCsv(entityType: string): boolean {
  return CSV_CAPABLE_ENTITY_TYPES.has(entityType);
}
