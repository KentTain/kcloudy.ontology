import { useUserStore } from "@/framework/stores";

/**
 * OM 权限形状 → iam 权限码适配层（迁移计划 §5.4）。
 *
 * Alon 组件按 OM 用户角色/团队计算按钮显隐；本项目权限源为 iam 权限码
 * `ontology:{resource}:{read|write}`。本层把实体类型映射到后端
 * permission_resource，供移植的 resolver 消费——前端隐藏不替代后端鉴权。
 */

/** OM 权限形状（Alon 组件消费的最小集）。 */
export interface OmEntityPermissions {
  view: boolean;
  edit: boolean;
  delete: boolean;
  restore?: boolean;
  create?: boolean;
}

/** 实体类型 → 后端 permission_resource（与 entities/ 注册表对齐，见附件 B）。 */
const RESOURCE_BY_ENTITY: Record<string, string> = {
  glossary: "glossary",
  glossaryTerm: "term",
  classification: "classification",
  tag: "tag",
  metric: "metric",
  domain: "domain",
  dataProduct: "dataproduct",
  databaseService: "service",
  dashboardService: "service",
  apiService: "service",
  messagingService: "service",
  pipelineService: "service",
  storageService: "service",
  mlmodelService: "service",
  searchService: "service",
  metadataService: "service",
  driveService: "service",
  database: "database",
  databaseSchema: "database-schema",
  table: "table",
  dashboard: "dashboard",
  apiCollection: "api-collection",
  apiEndpoint: "api-endpoint",
  topic: "topic",
  pipeline: "data-pipeline",
  mlmodel: "mlmodel",
  container: "container",
  storedProcedure: "stored-procedure",
  query: "query",
  dashboardDataModel: "dashboard-data-model",
  searchIndex: "search-index",
  chart: "chart",
  testSuite: "quality",
  testCase: "quality",
  testDefinition: "test-definition",
  ingestionPipeline: "pipeline",
  eventSubscription: "alert",
  notificationTemplate: "template",
  kpi: "kpi",
  insightChart: "insight-chart",
  dataContract: "data-contract",
};

/** 资源归属声明模块（MI 底座化批 C5）：service/pipeline 归 meta，其余归 ontology */
const RESOURCE_MODULE_BY_RESOURCE: Record<string, string> = {
  service: "meta",
  pipeline: "meta",
};

/** 按实体类型解析 iam 权限码 → OM 权限形状。 */
export function resolveOmPermissions(entityType: string): OmEntityPermissions {
  const iam = useUserStore();
  const resource = RESOURCE_BY_ENTITY[entityType] ?? entityType;
  const declaringModule = RESOURCE_MODULE_BY_RESOURCE[resource] ?? "ontology";
  const canRead = iam.hasPermission(`${declaringModule}:${resource}:read`);
  const canWrite = iam.hasPermission(`${declaringModule}:${resource}:write`);
  return {
    view: canRead,
    edit: canWrite,
    delete: canWrite,
    restore: canWrite,
    create: canWrite,
  };
}

/**
 * OM isAdmin 投影：映射 ontologyAdmin（`ontology:*:*`，OM isAdmin 语义）的管理员
 * 分界。角色梯度中仅 Admin 含数据源接入与设置面权限——以 `meta:service:write`
 * 为代表码判定（Steward/Viewer 均不含）；后端鉴权仍按资源级权限码逐点校验，
 * 前端显隐不放大权限。
 */
export function resolveOmAdmin(): boolean {
  const iam = useUserStore();
  return iam.hasPermission("meta:service:write");
}
