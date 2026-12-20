import { type EntityReference, metadataClient, type ServiceCategory } from "@/ontology/api/om";
import {
  isMetadataAssetType,
  type MetadataAssetType,
  metadataAssetLabels,
} from "@/ontology/api/om/models/metadata-asset";
import {
  getTeamDetailPath,
  TEAM_DETAIL_FIELDS,
} from "@/ontology/components/om/common/team-detail-utils";
import {
  getUserDetailPath,
  USER_DETAIL_FIELDS,
} from "@/ontology/components/om/common/user-detail-utils";
import type { OntologyNode } from "@/ontology/components/om/governance/ontology/types";

export type KnowledgeGraphNodeDetail = Record<string, unknown>;

export interface KnowledgeGraphDetailField {
  label: string;
  value: string;
}

export interface KnowledgeGraphDetailGroup {
  items: string[];
  label: string;
}

interface FieldDefinition {
  format?: (value: unknown) => string;
  label: string;
  paths: string[];
}

interface ServiceDefinition {
  category: ServiceCategory;
  label: string;
  tab: string;
}

const SERVICE_DEFINITIONS: Record<string, ServiceDefinition> = {
  apiService: { category: "apiServices", label: "API 服务", tab: "api" },
  dashboardService: { category: "dashboardServices", label: "仪表盘服务", tab: "dashboards" },
  databaseService: { category: "databaseServices", label: "数据源", tab: "databases" },
  driveService: { category: "driveServices", label: "Drive 服务", tab: "drives" },
  messagingService: { category: "messagingServices", label: "消息服务", tab: "messaging" },
  metadataService: { category: "metadataServices", label: "元数据服务", tab: "metadata" },
  mlmodelService: { category: "mlmodelServices", label: "机器学习服务", tab: "ml-models" },
  pipelineService: { category: "pipelineServices", label: "工作流服务", tab: "pipelines" },
  searchService: { category: "searchServices", label: "搜索服务", tab: "search" },
  securityService: { category: "securityServices", label: "安全服务", tab: "security" },
  storageService: { category: "storageServices", label: "存储服务", tab: "storages" },
};

const ROUTE_PREFIXES: Partial<Record<MetadataAssetType, string>> = {
  apiCollection: "/ontology/api-collection",
  database: "/ontology/database",
  databaseSchema: "/ontology/database-schema",
  dataProduct: "/ontology/data-marketplace/data-product",
  domain: "/ontology/data-marketplace/domains",
  glossaryTerm: "/ontology/governance/glossary",
  metric: "/ontology/governance/metrics",
  table: "/ontology/database-table",
  tag: "/ontology/governance/categories",
};

const MANUAL_TYPE_LABELS: Record<string, string> = {
  classification: "分类",
  glossary: "业务术语",
  persona: "人设",
  policy: "策略",
  role: "角色",
  team: "团队",
  user: "用户",
  ...Object.fromEntries(
    Object.entries(SERVICE_DEFINITIONS).map(([type, definition]) => [type, definition.label])
  ),
};

const CANONICAL_TYPES = [
  ...Object.keys(metadataAssetLabels),
  ...Object.keys(SERVICE_DEFINITIONS),
  ...Object.keys(MANUAL_TYPE_LABELS),
];

const TYPE_BY_NORMALIZED_VALUE = new Map(
  CANONICAL_TYPES.map((type) => [normalizeTypeKey(type), type])
);
TYPE_BY_NORMALIZED_VALUE.set("column", "tableColumn");
TYPE_BY_NORMALIZED_VALUE.set("schema", "databaseSchema");
TYPE_BY_NORMALIZED_VALUE.set("mlmodelservice", "mlmodelService");

const FIELD_DEFINITIONS: Record<string, FieldDefinition[]> = {
  apiCollection: [field("端点地址", "endpointURL"), field("服务", "service")],
  apiEndpoint: [
    field("端点地址", "endpointURL"),
    field("请求方法", "requestMethod"),
    field("API 集合", "apiCollection"),
    field("服务", "service"),
  ],
  chart: [
    field("图表类型", "chartType"),
    field("服务类型", "serviceType"),
    field("服务", "service"),
    field("源地址", "sourceUrl"),
  ],
  classification: [
    field("提供方", "provider"),
    field("标签数量", "termCount"),
    field("使用次数", "usageCount"),
    booleanField("互斥", "mutuallyExclusive"),
  ],
  container: [
    field("对象数量", "numberOfObjects"),
    field("字段数量", "dataModel.columns", countValue),
    field("服务类型", "serviceType"),
    field("服务", "service"),
  ],
  dashboard: [field("项目", "project"), field("服务", "service"), field("源地址", "sourceUrl")],
  dashboardDataModel: [field("数据模型类型", "dataModelType"), field("服务", "service")],
  database: [field("服务", "service"), field("近 7 日使用量", "usageSummary.weeklyStats.count")],
  databaseSchema: [
    field("服务", "service"),
    field("数据库", "database"),
    field("近 7 日使用量", "usageSummary.weeklyStats.count"),
  ],
  directory: [
    field("子目录数量", "numberOfSubDirectories"),
    field("文件数量", "numberOfFiles"),
    field("服务类型", "serviceType"),
  ],
  domain: [field("域类型", "domainType"), field("父域", "parent")],
  file: [
    field("文件扩展名", "fileExtension"),
    field("文件类型", "fileType"),
    field("文件版本", "fileVersion"),
    field("服务类型", "serviceType"),
  ],
  glossary: [
    field("提供方", "provider"),
    field("术语数量", "termCount"),
    field("使用次数", "usageCount"),
    booleanField("互斥", "mutuallyExclusive"),
  ],
  glossaryTerm: [
    field("业务术语", "glossary"),
    field("父术语", "parent"),
    field("状态", "entityStatus"),
    field("同义词", "synonyms"),
    field("使用次数", "usageCount"),
    booleanField("互斥", "mutuallyExclusive"),
  ],
  metric: [
    field("指标类型", "metricType"),
    field("计量单位", "unitOfMeasurement"),
    field("粒度", "granularity"),
  ],
  mlmodel: [
    field("算法", "algorithm"),
    field("目标", "target"),
    field("服务地址", "server"),
    field("仪表盘", "dashboard"),
  ],
  pipeline: [field("服务", "service"), field("源地址", "sourceUrl")],
  searchIndex: [field("服务", "service")],
  spreadsheet: [field("文件版本", "fileVersion"), field("服务类型", "serviceType")],
  storedProcedure: [
    field("服务", "service"),
    field("数据库", "database"),
    field("Schema", "databaseSchema", "schema"),
    field("语言", "storedProcedureCode.language"),
  ],
  table: [
    field("表类型", "tableType"),
    field("服务", "service"),
    field("数据库", "database"),
    field("Schema", "databaseSchema", "schema"),
    field("字段数量", "columns", countValue),
    field("行数", "profile.rowCount"),
    field("近 7 日使用量", "usageSummary.weeklyStats.count"),
  ],
  tableColumn: [
    field("数据类型", "dataTypeDisplay", "dataType"),
    field("约束", "constraint"),
    field("数据表", "table"),
    field("数据库", "database"),
    field("Schema", "databaseSchema"),
  ],
  tag: [
    field("分类", "classification"),
    field("父标签", "parent"),
    field("提供方", "provider"),
    field("使用次数", "usageCount"),
    booleanField("已弃用", "deprecated"),
    booleanField("互斥", "mutuallyExclusive"),
  ],
  team: [
    field("团队类型", "teamType"),
    field("邮箱", "email"),
    field("用户数量", "userCount"),
    booleanField("允许加入", "isJoinable"),
  ],
  topic: [
    field("分区数量", "partitions"),
    field("副本因子", "replicationFactor"),
    field("保留大小", "retentionSize"),
    field("清理策略", "cleanupPolicies"),
    field("最大消息大小", "maximumMessageSize"),
    field("Schema 类型", "messageSchema.schemaType"),
  ],
  user: [
    field("邮箱", "email"),
    booleanField("管理员", "isAdmin"),
    booleanField("机器人账号", "isBot"),
    field("时区", "timezone"),
    field("最近登录", "lastLoginTime", timestampValue),
    field("最近活动", "lastActivityTime", timestampValue),
  ],
  worksheet: [
    field("字段数量", "columnCount"),
    field("行数", "rowCount"),
    field("服务类型", "serviceType"),
  ],
};

const DEFAULT_FIELDS = [
  field("服务类型", "serviceType"),
  field("服务", "service"),
  field("更新人", "updatedBy"),
  field("更新时间", "updatedAt", timestampValue),
];

export function normalizeKnowledgeGraphNodeType(type?: string): string {
  if (!type) {
    return "";
  }
  return TYPE_BY_NORMALIZED_VALUE.get(normalizeTypeKey(type)) ?? type;
}

export function knowledgeGraphNodeTypeLabel(type?: string): string {
  const normalized = normalizeKnowledgeGraphNodeType(type);
  if (isMetadataAssetType(normalized)) {
    return metadataAssetLabels[normalized];
  }
  return (MANUAL_TYPE_LABELS[normalized] ?? normalized) || "未知类型";
}

export function createKnowledgeGraphNodeFallback(node: OntologyNode): KnowledgeGraphNodeDetail {
  const raw = asRecord(node.searchSource);
  const type = normalizeKnowledgeGraphNodeType(node.type);
  return {
    ...raw,
    description: raw.description ?? node.description,
    displayName: raw.displayName ?? node.label,
    entityType: type,
    fullyQualifiedName: raw.fullyQualifiedName ?? node.fullyQualifiedName,
    id: raw.entityId ?? raw.id ?? node.id,
    name: raw.name ?? node.label,
    owners: raw.owners ?? (raw.owner ? [raw.owner] : undefined),
    type,
  };
}

export function canLoadKnowledgeGraphNodeDetail(node: OntologyNode): boolean {
  const type = normalizeKnowledgeGraphNodeType(node.type);
  if (!knowledgeGraphNodeLookupName(node)) {
    return false;
  }
  return Boolean(
    type === "user" ||
      type === "team" ||
      type === "classification" ||
      type === "glossary" ||
      type === "glossaryTerm" ||
      type === "tag" ||
      type === "domain" ||
      type === "dataProduct" ||
      SERVICE_DEFINITIONS[type] ||
      (isMetadataAssetType(type) && type !== "tableColumn" && type !== "query")
  );
}

export async function loadKnowledgeGraphNodeDetail(
  node: OntologyNode
): Promise<KnowledgeGraphNodeDetail> {
  const fallback = createKnowledgeGraphNodeFallback(node);
  const type = normalizeKnowledgeGraphNodeType(node.type);
  const lookupName = knowledgeGraphNodeLookupName(node);
  if (!lookupName) {
    return fallback;
  }

  let loaded: object | undefined;
  if (type === "user") {
    loaded = await metadataClient.api.members.getUserByName(lookupName, {
      fields: USER_DETAIL_FIELDS,
      include: "all",
    });
  } else if (type === "team") {
    loaded = await metadataClient.api.members.getTeamByName(lookupName, {
      fields: TEAM_DETAIL_FIELDS,
      include: "all",
    });
  } else if (type === "classification") {
    loaded = await metadataClient.api.categories.getClassificationByName(lookupName, {
      fields: ["owners", "reviewers", "domains", "usageCount", "termCount"],
    });
  } else if (type === "glossary") {
    loaded = await metadataClient.api.glossary.getGlossaryByName(lookupName);
  } else if (type === "glossaryTerm") {
    loaded = await metadataClient.api.glossary.getGlossaryTermByFqn(lookupName);
  } else if (type === "tag") {
    loaded = await metadataClient.api.categories.getTagByFqn(lookupName, {
      fields: ["owners", "reviewers", "domains", "children", "parent", "usageCount"],
    });
  } else if (type === "domain") {
    loaded = await metadataClient.api.domain.getDomainByName(lookupName, {
      fields: ["owners", "tags", "extension"],
    });
  } else if (type === "dataProduct") {
    loaded = await metadataClient.api.dataProduct.getDataProductByFqn(lookupName);
  } else if (SERVICE_DEFINITIONS[type]) {
    loaded = await metadataClient.api.settingsServices.getServiceByFqn(
      SERVICE_DEFINITIONS[type].category,
      lookupName,
      {
        fields: "owners,domains,tags",
        include: "all",
      }
    );
  } else if (isMetadataAssetType(type) && type !== "tableColumn" && type !== "query") {
    loaded = await metadataClient.api.explore.getAssetDetail(type, lookupName);
  }

  return loaded ? { ...fallback, ...asRecord(loaded), entityType: type, type } : fallback;
}

export function knowledgeGraphNodeDetailRoute(
  node: OntologyNode,
  detail?: KnowledgeGraphNodeDetail | null
): string | undefined {
  const type = normalizeKnowledgeGraphNodeType(node.type);
  const value = detail ?? createKnowledgeGraphNodeFallback(node);
  const fqn = firstString(
    value.fullyQualifiedName,
    value.name,
    node.fullyQualifiedName,
    knowledgeGraphNodeLookupName(node)
  );
  if (!fqn) {
    return undefined;
  }

  if (isMetadataAssetType(type) && ROUTE_PREFIXES[type]) {
    return `${ROUTE_PREFIXES[type]}/${encodeURIComponent(fqn)}`;
  }
  if (type === "user") {
    return getUserDetailPath(fqn);
  }
  if (type === "team") {
    return getTeamDetailPath(fqn);
  }
  if (type === "classification") {
    return `/ontology/governance/categories?classification=${encodeURIComponent(fqn)}`;
  }
  if (type === "glossary") {
    return `/ontology/governance/glossary?glossary=${encodeURIComponent(fqn)}`;
  }
  if (type === "role") {
    return `/ontology/settings/access/roles/${encodeURIComponent(fqn)}`;
  }
  if (type === "policy") {
    return `/ontology/settings/access/policies/${encodeURIComponent(fqn)}`;
  }
  const service = SERVICE_DEFINITIONS[type];
  return service
    ? `/ontology/settings/service/${service.tab}/${encodeURIComponent(fqn)}`
    : undefined;
}

export function knowledgeGraphDetailDisplayName(
  node: OntologyNode,
  detail: KnowledgeGraphNodeDetail
): string {
  return firstString(detail.displayName, detail.name, node.label) ?? "节点详情";
}

export function knowledgeGraphDetailDescription(
  node: OntologyNode,
  detail: KnowledgeGraphNodeDetail
): string {
  return firstString(detail.description, node.description) ?? "暂无描述";
}

export function knowledgeGraphDetailIdentity(node: OntologyNode, detail: KnowledgeGraphNodeDetail) {
  return {
    fqn: firstString(detail.fullyQualifiedName, node.fullyQualifiedName) ?? "-",
    id: firstString(detail.id, detail.entityId, node.id) ?? "-",
  };
}

export function buildKnowledgeGraphDetailFields(
  node: OntologyNode,
  detail: KnowledgeGraphNodeDetail
): KnowledgeGraphDetailField[] {
  const type = normalizeKnowledgeGraphNodeType(node.type);
  const definitions = [...(FIELD_DEFINITIONS[type] ?? []), ...DEFAULT_FIELDS];
  const labels = new Set<string>();
  const result: KnowledgeGraphDetailField[] = [];

  for (const definition of definitions) {
    if (labels.has(definition.label)) {
      continue;
    }
    const raw = firstDefined(definition.paths.map((path) => valueAtPath(detail, path)));
    if (raw === undefined || raw === null || raw === "") {
      continue;
    }
    const value = definition.format ? definition.format(raw) : displayValue(raw);
    if (!value) {
      continue;
    }
    labels.add(definition.label);
    result.push({ label: definition.label, value });
  }
  return result;
}

export function buildKnowledgeGraphReferenceGroups(
  node: OntologyNode,
  detail: KnowledgeGraphNodeDetail
): KnowledgeGraphDetailGroup[] {
  const type = normalizeKnowledgeGraphNodeType(node.type);
  let definitions: Array<[string, string]>;

  if (type === "user") {
    definitions = [
      ["所属团队", "teams"],
      ["角色", "roles"],
      ["人设", "personas"],
      ["域", "domains"],
    ];
  } else if (type === "team") {
    definitions = [
      ["所有者", "owners"],
      ["域", "domains"],
      ["父团队", "parents"],
      ["子团队", "children"],
      ["用户", "users"],
      ["默认角色", "defaultRoles"],
      ["策略", "policies"],
    ];
  } else if (type === "glossaryTerm") {
    definitions = [
      ["所有者", "owners"],
      ["审核人", "reviewers"],
      ["域", "domains"],
      ["相关术语", "relatedTerms"],
      ["子术语", "children"],
      ["数据产品", "dataProducts"],
    ];
  } else if (type === "tag") {
    definitions = [
      ["所有者", "owners"],
      ["审核人", "reviewers"],
      ["域", "domains"],
      ["子标签", "children"],
    ];
  } else if (type === "classification" || type === "glossary") {
    definitions = [
      ["所有者", "owners"],
      ["审核人", "reviewers"],
      ["域", "domains"],
    ];
  } else if (type === "dataProduct") {
    definitions = [
      ["所有者", "owners"],
      ["域", "domains"],
    ];
  } else if (type === "domain") {
    definitions = [
      ["所有者", "owners"],
      ["审核人", "reviewers"],
    ];
  } else if (SERVICE_DEFINITIONS[type]) {
    definitions = [
      ["所有者", "owners"],
      ["域", "domains"],
    ];
  } else {
    definitions = [
      ["所有者", "owners"],
      ["域", "domains"],
      ["数据产品", "dataProducts"],
    ];
  }

  const groups = definitions.map(([label, path]) => ({
    items: referenceItems(valueAtPath(detail, path)),
    label,
  }));
  return isMetadataAssetType(type) ||
    SERVICE_DEFINITIONS[type] ||
    ["classification", "glossary", "team", "user"].includes(type)
    ? groups
    : groups.filter((group) => group.items.length > 0);
}

export function buildKnowledgeGraphTagGroups(
  detail: KnowledgeGraphNodeDetail
): KnowledgeGraphDetailGroup[] {
  const tags = Array.isArray(detail.tags) ? detail.tags : [];
  const tier = tags.filter((tag) => tagFqn(tag).startsWith("Tier."));
  const glossaryTerms = tags.filter((tag) => tagSource(tag) === "Glossary");
  const classificationTags = tags.filter(
    (tag) => tagSource(tag) !== "Glossary" && !tagFqn(tag).startsWith("Tier.")
  );

  return [
    { items: referenceItems(detail.tier ?? tier), label: "分级" },
    { items: referenceItems(glossaryTerms), label: "术语" },
    { items: referenceItems(classificationTags), label: "标签" },
  ].filter((group) => group.items.length > 0);
}

function knowledgeGraphNodeLookupName(node: OntologyNode): string | undefined {
  const raw = asRecord(node.searchSource);
  return firstString(node.fullyQualifiedName, raw.fullyQualifiedName, raw.name, node.label);
}

function normalizeTypeKey(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]/g, "");
}

function field(
  label: string,
  ...pathsAndFormatter: Array<string | ((value: unknown) => string)>
): FieldDefinition {
  const formatter = pathsAndFormatter.find(
    (item): item is (value: unknown) => string => typeof item === "function"
  );
  return {
    format: formatter,
    label,
    paths: pathsAndFormatter.filter((item): item is string => typeof item === "string"),
  };
}

function booleanField(label: string, path: string): FieldDefinition {
  return field(label, path, (value) => (value ? "是" : "否"));
}

function asRecord(value: unknown): KnowledgeGraphNodeDetail {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as KnowledgeGraphNodeDetail)
    : {};
}

function valueAtPath(value: unknown, path: string): unknown {
  return path.split(".").reduce<unknown>((current, key) => asRecord(current)[key], value);
}

function firstDefined(values: unknown[]): unknown {
  return values.find((value) => value !== undefined && value !== null && value !== "");
}

function firstString(...values: unknown[]): string | undefined {
  const value = values.find((item) => typeof item === "string" && item.trim()) as
    | string
    | undefined;
  return value?.trim();
}

function displayValue(value: unknown): string {
  if (typeof value === "string") {
    return value;
  }
  if (typeof value === "number") {
    return value.toLocaleString("zh-CN");
  }
  if (typeof value === "boolean") {
    return value ? "是" : "否";
  }
  if (Array.isArray(value)) {
    return value.map(displayValue).filter(Boolean).join("、");
  }
  const record = asRecord(value);
  return (
    firstString(record.displayName, record.name, record.fullyQualifiedName, record.tagFQN) ?? ""
  );
}

function countValue(value: unknown): string {
  return Array.isArray(value) ? value.length.toLocaleString("zh-CN") : displayValue(value);
}

function timestampValue(value: unknown): string {
  if (typeof value !== "number" && typeof value !== "string") {
    return "";
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? displayValue(value)
    : date.toLocaleString("zh-CN", { hour12: false });
}

function referenceItems(value: unknown): string[] {
  const values = Array.isArray(value)
    ? value
    : value === undefined || value === null
      ? []
      : [value];
  return values.map(referenceItem).filter((item): item is string => Boolean(item));
}

function referenceItem(value: unknown): string | undefined {
  if (typeof value === "string") {
    return value;
  }
  const record = asRecord(value);
  if (record.term) {
    return referenceItem(record.term);
  }
  const reference = record as EntityReference & { tagFQN?: string };
  return firstString(
    reference.displayName,
    reference.name,
    reference.fullyQualifiedName,
    reference.tagFQN
  );
}

function tagFqn(value: unknown): string {
  return firstString(asRecord(value).tagFQN) ?? "";
}

function tagSource(value: unknown): string {
  return firstString(asRecord(value).source) ?? "";
}
