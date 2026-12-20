import type {
  Domain,
  FeedThreadSummary,
  Kpi,
  KpiChartPoint,
  KpiResult,
  KpiResultPoint,
  MetadataAsset,
  MyDataQueryFilter,
  RecentlyViewedItem,
  SearchBucket,
  TotalAssetsByDate,
  TotalAssetsChartRawItem,
} from "@/ontology/api/om";
import {
  isMetadataAssetType,
  type MetadataAssetType,
  metadataAssetLabels,
} from "@/ontology/api/om/models/metadata-asset";
import { getAssetDetailRoute, normalizeAssetRecord } from "../asset-manager/asset-manager-utils";
import { getKpiResultValue } from "../data-insights/data-insights-utils";

export const PAGE_SIZE_BASE = 15;
export const PAGE_SIZE_MEDIUM = 25;
export const CHART_WIDGET_DAYS_DURATION = 30;

export type SortKey = "latest" | "a-to-z" | "z-to-a";
export type ServiceSortKey = SortKey | "high-to-low" | "low-to-high";
export type FeedFilterKey = "ALL" | "OWNER" | "FOLLOWS";
export type TotalAssetsRangeKey = "last_7_days" | "last_14_days";

export interface MyDataSuggestionGroup {
  entityType: string;
  items: MetadataAsset[];
  label: string;
}

const SUGGESTION_GROUP_ORDER: MetadataAssetType[] = [
  "table",
  "tableColumn",
  "topic",
  "dashboard",
  "pipeline",
  "mlmodel",
  "container",
  "searchIndex",
  "storedProcedure",
  "dashboardDataModel",
  "glossaryTerm",
  "database",
  "databaseSchema",
  "tag",
  "dataProduct",
  "chart",
  "apiCollection",
  "apiEndpoint",
  "metric",
  "directory",
  "file",
  "spreadsheet",
  "worksheet",
  "query",
  "domain",
];

const suggestionGroupLabels: Partial<Record<MetadataAssetType, string>> = {
  apiCollection: "API 集合",
  apiEndpoint: "API 端点",
  chart: "图表",
  container: "容器",
  dashboard: "仪表盘",
  dashboardDataModel: "数据模型",
  database: "数据库",
  databaseSchema: "数据库 Schema",
  dataProduct: "数据产品",
  directory: "目录",
  domain: "域",
  file: "文件",
  glossaryTerm: "术语",
  metric: "业务指标",
  mlmodel: "机器学习模型",
  pipeline: "采集任务",
  query: "查询",
  searchIndex: "搜索索引",
  spreadsheet: "电子表格",
  storedProcedure: "存储过程",
  table: "数据表",
  tableColumn: "数据列",
  tag: "标签",
  topic: "主题",
  worksheet: "工作表",
};

export const sortOptions: Array<{ label: string; value: SortKey }> = [
  { label: "最新", value: "latest" },
  { label: "A 到 Z", value: "a-to-z" },
  { label: "Z 到 A", value: "z-to-a" },
];

export const serviceSortOptions: Array<{
  label: string;
  value: ServiceSortKey;
}> = [
  { label: "从高到低", value: "high-to-low" },
  { label: "从低到高", value: "low-to-high" },
  { label: "A 到 Z", value: "a-to-z" },
  { label: "Z 到 A", value: "z-to-a" },
];

export const feedFilterOptions: Array<{ label: string; value: FeedFilterKey }> = [
  { label: "全部活动", value: "ALL" },
  { label: "我的数据", value: "OWNER" },
  { label: "关注", value: "FOLLOWS" },
];

export const totalAssetsRangeOptions: Array<{
  days: number;
  label: string;
  value: TotalAssetsRangeKey;
}> = [
  { days: 7, label: "最近 7 天", value: "last_7_days" },
  { days: 14, label: "最近 14 天", value: "last_14_days" },
];

export const chartPalette = [
  "#2563eb",
  "#16a34a",
  "#f59e0b",
  "#dc2626",
  "#7c3aed",
  "#0891b2",
  "#db2777",
  "#4f46e5",
  "#65a30d",
  "#ea580c",
];

export function getSortField(sort: SortKey | ServiceSortKey): string {
  return sort === "a-to-z" || sort === "z-to-a" ? "displayName.keyword" : "updatedAt";
}

export function getSortOrder(sort: SortKey | ServiceSortKey): "asc" | "desc" {
  return sort === "a-to-z" || sort === "low-to-high" ? "asc" : "desc";
}

export function sortAssets<T extends MetadataAsset>(items: T[], sort: SortKey): T[] {
  return [...items].sort((left, right) => {
    const leftName = getAssetDisplayName(left).toLowerCase();
    const rightName = getAssetDisplayName(right).toLowerCase();

    if (sort === "a-to-z") {
      return leftName.localeCompare(rightName);
    }
    if (sort === "z-to-a") {
      return rightName.localeCompare(leftName);
    }

    return (right.updatedAt ?? 0) - (left.updatedAt ?? 0);
  });
}

export function sortServiceBuckets(items: SearchBucket[], sort: ServiceSortKey): SearchBucket[] {
  return [...items].sort((left, right) => {
    if (sort === "a-to-z") {
      return left.key.localeCompare(right.key);
    }
    if (sort === "z-to-a") {
      return right.key.localeCompare(left.key);
    }
    if (sort === "low-to-high") {
      return left.doc_count - right.doc_count;
    }
    return right.doc_count - left.doc_count;
  });
}

export function getAssetDisplayName(asset: Partial<MetadataAsset>): string {
  return (
    asset.displayName || asset.name || asset.fullyQualifiedName?.split(".").at(-1) || "未命名资产"
  );
}

export function formatEntityType(type?: string): string {
  if (!type) {
    return "资产";
  }

  return isMetadataAssetType(type) ? metadataAssetLabels[type] : startCase(type);
}

export function formatServiceType(value?: string): string {
  return value ? startCase(value) : "数据资产";
}

export function formatNumber(value?: number): string {
  return Number(value ?? 0).toLocaleString();
}

export function formatTime(value?: number): string {
  if (!value) {
    return "未知时间";
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "未知时间";
  }

  return date.toLocaleDateString("zh-CN", {
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    month: "2-digit",
  });
}

export function formatRelativeTime(value?: number): string {
  if (!value) {
    return "未知时间";
  }

  const date = new Date(value);
  const timestamp = date.getTime();
  if (Number.isNaN(timestamp)) {
    return "未知时间";
  }

  const diffSeconds = Math.max(0, Math.floor((Date.now() - timestamp) / 1000));
  if (diffSeconds < 60) {
    return "刚刚";
  }

  const diffMinutes = Math.floor(diffSeconds / 60);
  if (diffMinutes < 60) {
    return `${diffMinutes} 分钟前`;
  }

  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) {
    return `${diffHours} 小时前`;
  }

  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) {
    return `${diffDays} 天前`;
  }

  return formatTime(value);
}

export function getExploreSearchPath(keyword: string, domainFqn?: string): string {
  const value = keyword.trim();
  if (!value) {
    return "/ontology/explore";
  }

  const query = new URLSearchParams({ search: value });
  if (domainFqn) {
    query.set("domainFqn", domainFqn);
  }

  return `/ontology/explore?${query.toString()}`;
}

export function getDomainFqn(
  domain?: Pick<Domain, "displayName" | "fullyQualifiedName" | "name">
): string | undefined {
  return (
    domain?.fullyQualifiedName?.trim() ||
    domain?.name?.trim() ||
    domain?.displayName?.trim() ||
    undefined
  );
}

export function escapeSearchQuery(value: string): string {
  return value.replace(/[+\-=!(){}[\]^"~*?:\\/|&]/g, "\\$&");
}

export function groupSearchSuggestions(
  items: MetadataAsset[],
  maxItemsPerType = 5
): MyDataSuggestionGroup[] {
  const itemsByType = new Map<string, MetadataAsset[]>();

  for (const item of items) {
    const entityType = String(item.entityType ?? item.type ?? "");
    if (!entityType) {
      continue;
    }

    const groupItems = itemsByType.get(entityType) ?? [];
    if (groupItems.length < maxItemsPerType) {
      groupItems.push(item);
      itemsByType.set(entityType, groupItems);
    }
  }

  const orderedTypes = [
    ...SUGGESTION_GROUP_ORDER.filter((entityType) => itemsByType.has(entityType)),
    ...[...itemsByType.keys()].filter((entityType) => !isMetadataAssetType(entityType)).sort(),
  ];

  return orderedTypes.map((entityType) => ({
    entityType,
    items: itemsByType.get(entityType) ?? [],
    label: isMetadataAssetType(entityType)
      ? (suggestionGroupLabels[entityType] ?? metadataAssetLabels[entityType])
      : startCase(entityType),
  }));
}

export function getExploreServiceTypePath(serviceType: string, domainFqn?: string): string {
  const query = new URLSearchParams({ serviceType });
  if (domainFqn) {
    query.set("domainFqn", domainFqn);
  }

  return `/ontology/explore?${query.toString()}`;
}

export function getEntityPath(
  item: { entityType?: string; fqn?: string; fullyQualifiedName?: string; href?: string },
  domainFqn?: string
): string | undefined {
  const fullyQualifiedName = item.fullyQualifiedName || item.fqn;
  if (!item.entityType || !fullyQualifiedName) {
    return item.href;
  }

  if (isMetadataAssetType(item.entityType)) {
    const detailRoute = getAssetDetailRoute(
      normalizeAssetRecord({
        entityType: item.entityType,
        fullyQualifiedName,
        name: fullyQualifiedName.split(".").at(-1) || fullyQualifiedName,
      })
    );
    if (typeof detailRoute === "string") {
      return detailRoute;
    }
  }

  const query = new URLSearchParams({
    entityType: item.entityType,
    search: fullyQualifiedName,
  });
  if (domainFqn) {
    query.set("domainFqn", domainFqn);
  }

  return `/ontology/explore?${query.toString()}`;
}

export interface FeedEntityInfo {
  displayName: string;
  entityType?: string;
  fullyQualifiedName?: string;
}

export function getFeedEntityInfo(feed: FeedThreadSummary): FeedEntityInfo {
  const parsed = parseEntityLink(feed.about ?? feed.entityLink ?? "");
  const entityType = feed.entityRef?.type ?? parsed?.entityType;
  const fullyQualifiedName = feed.entityRef?.fullyQualifiedName ?? parsed?.fullyQualifiedName;
  const displayName =
    feed.entityRef?.displayName ||
    feed.entityRef?.name ||
    feed.feedInfo?.entitySpecificInfo?.entity?.displayName ||
    feed.feedInfo?.entitySpecificInfo?.entity?.name ||
    getEntityDisplayName(entityType, fullyQualifiedName);

  return {
    displayName,
    entityType,
    fullyQualifiedName,
  };
}

/** 实体变更活动记录（连接库编辑保存写入）的消息头段；正文取其后明细 */
const CHANGE_RECORD_HEADER = "更新了基础信息";

export function getFeedHeaderText(feed: FeedThreadSummary): string {
  if ((feed.message ?? "").startsWith(CHANGE_RECORD_HEADER)) {
    return CHANGE_RECORD_HEADER;
  }
  const operation = getOperationText(feed.fieldOperation);
  const cardStyle = feed.cardStyle;

  if (feed.feedInfo?.fieldName === "assets") {
    return `${getActionText(cardStyle)}资产`;
  }

  if (cardStyle === "customProperties") {
    return "更新了自定义属性";
  }

  if (cardStyle === "testCaseResult") {
    return "更新了测试结果";
  }

  if (cardStyle === "description") {
    return `${operation}了描述`;
  }

  if (cardStyle === "tags") {
    return `${getOperationPastText(feed.fieldOperation)} 标签 为`;
  }

  if (cardStyle === "owner") {
    return `${getOperationPastText(feed.fieldOperation)} 所有者 为`;
  }

  if (cardStyle === "entityCreated") {
    return "已添加";
  }

  if (cardStyle === "entityDeleted") {
    return "已删除";
  }

  if (cardStyle === "entitySoftDeleted") {
    return "已软删除";
  }

  return "发布于";
}

export function getFeedBodyText(feed: FeedThreadSummary): string {
  const raw = feed.message ?? "";
  // 变更记录：头段（更新了基础信息）已作卡片头，正文取其后明细
  if (raw.startsWith(CHANGE_RECORD_HEADER)) {
    return cleanFeedMarkdown(raw.slice(CHANGE_RECORD_HEADER.length + 1) || raw);
  }
  const body =
    feed.cardStyle === "description"
      ? feed.feedInfo?.entitySpecificInfo?.entity?.description || raw
      : raw;

  return cleanFeedMarkdown(body ?? "");
}

export function getUserInitials(name?: string): string {
  const value = (name || "系统").trim();
  return (value[0] ?? "系").toUpperCase();
}

export function toRecentlyViewedItem(asset: MetadataAsset): RecentlyViewedItem {
  const now = Date.now();
  return {
    displayName: asset.displayName,
    entityType: String(asset.entityType ?? asset.type ?? "asset"),
    fqn: asset.fullyQualifiedName ?? asset.name,
    fullyQualifiedName: asset.fullyQualifiedName ?? asset.name,
    id: asset.id,
    name: asset.name,
    serviceType: asset.serviceType,
    timestamp: now,
    updatedAt: now,
  };
}

export function buildDomainFilter(domainFqn?: string): MyDataQueryFilter | undefined {
  const normalizedDomainFqn = domainFqn?.trim();
  if (!normalizedDomainFqn) {
    return undefined;
  }

  return {
    query: {
      bool: {
        must: [
          {
            bool: {
              should: [
                {
                  term: {
                    "domains.fullyQualifiedName": normalizedDomainFqn,
                  },
                },
                {
                  prefix: {
                    "domains.fullyQualifiedName": `${normalizedDomainFqn}.`,
                  },
                },
              ],
            },
          },
        ],
      },
    },
  };
}

export function combineFilters(
  ...filters: Array<MyDataQueryFilter | undefined>
): MyDataQueryFilter | undefined {
  const must = filters.flatMap((filter) => {
    const value = filter?.query?.bool?.must;
    if (!value) {
      return [];
    }
    return Array.isArray(value) ? value : [value];
  });
  const should = filters.flatMap((filter) => {
    const value = filter?.query?.bool?.should;
    if (!value) {
      return [];
    }
    return Array.isArray(value) ? value : [value];
  });

  if (!must.length && !should.length) {
    return undefined;
  }

  return {
    query: {
      bool: {
        ...(must.length ? { must } : {}),
        ...(should.length ? { should } : {}),
        ...(should.length ? { minimum_should_match: 1 } : {}),
      },
    },
  };
}

export function buildOwnerFilter(ownerIds: string[]): MyDataQueryFilter | undefined {
  const values = ownerIds.filter(Boolean);
  if (!values.length) {
    return undefined;
  }

  return {
    query: {
      bool: {
        minimum_should_match: 1,
        should: values.map((id) => ({
          nested: {
            path: "owners",
            query: {
              term: {
                "owners.id": id,
              },
            },
          },
        })),
      },
    },
  };
}

export function buildFollowerFilter(userId?: string): MyDataQueryFilter | undefined {
  if (!userId) {
    return undefined;
  }

  return {
    query: {
      bool: {
        must: [
          {
            term: {
              followers: userId,
            },
          },
        ],
      },
    },
  };
}

export function getMillisForPastDays(days: number): number {
  const date = new Date();
  date.setDate(date.getDate() - days);
  date.setHours(0, 0, 0, 0);
  return date.getTime();
}

export function normalizeKpiChartData(
  kpiResults: Array<{ kpi: Kpi; results: KpiResultPoint[] }>
): KpiChartPoint[] {
  const byDay = new Map<number, KpiChartPoint>();

  for (const item of kpiResults) {
    const key = item.kpi.fullyQualifiedName ?? item.kpi.name;
    for (const point of item.results) {
      const day = point.day;
      const row = byDay.get(day) ?? { day };
      row[key] = Number(point.count ?? 0);
      byDay.set(day, row);
    }
  }

  return [...byDay.values()].sort((left, right) => left.day - right.day);
}

export function normalizeLatestKpi(kpi: Kpi, result?: KpiResult): { label: string; value: string } {
  const raw = getKpiResultValue(result);
  const value =
    kpi.metricType === "PERCENTAGE" ? `${Number(raw).toFixed(1)}%` : formatNumber(Number(raw));

  return {
    label: kpi.displayName ?? kpi.name,
    value,
  };
}

export function normalizeTotalAssets(results: TotalAssetsChartRawItem[]): TotalAssetsByDate[] {
  const byDay = new Map<number, TotalAssetsByDate>();

  for (const item of results) {
    const row = byDay.get(item.day) ?? {
      day: item.day,
      dayLabel: new Date(item.day).toLocaleDateString("zh-CN", {
        day: "2-digit",
        month: "2-digit",
      }),
      total: 0,
      values: {},
    };

    row.values[item.group] = (row.values[item.group] ?? 0) + item.count;
    row.total += item.count;
    byDay.set(item.day, row);
  }

  return [...byDay.values()].sort((left, right) => left.day - right.day);
}

function startCase(value: string): string {
  return value
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[-_]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function parseEntityLink(value: string):
  | {
      entityType?: string;
      fullyQualifiedName?: string;
    }
  | undefined {
  const match = value.match(/<#E::([^<>:]+)::([^<>|]+?)(?:::[^<>|]+)?>/);
  if (!match?.[1] || !match[2]) {
    return undefined;
  }

  return {
    entityType: match[1],
    fullyQualifiedName: decodeFqn(match[2]),
  };
}

function getEntityDisplayName(entityType?: string, fqn?: string): string {
  if (!fqn) {
    return formatEntityType(entityType);
  }

  const normalized = decodeFqn(fqn).replaceAll(/(?:^"+)|(?:"+$)/g, "");
  const parts = normalized.split(".").filter(Boolean);

  if (entityType === "table" && parts.length >= 3) {
    return parts.slice(-3).join(".");
  }

  return parts.at(-1) ?? normalized;
}

function getOperationText(operation?: string): string {
  if (operation === "added") {
    return "添加";
  }
  if (operation === "deleted") {
    return "删除";
  }

  return "更新";
}

function getOperationPastText(operation?: string): string {
  if (operation === "deleted") {
    return "已删除";
  }
  if (operation === "updated") {
    return "已更新";
  }

  return "已添加";
}

function getActionText(cardStyle?: string): string {
  if (cardStyle === "entityDeleted") {
    return "删除了";
  }
  if (cardStyle === "entitySoftDeleted") {
    return "软删除了";
  }

  return "添加了";
}

function cleanFeedMarkdown(value: string): string {
  return value
    .replace(
      /<#E::([^<>:]+)::([^<>|]+?)(?:::[^<>|]+)?(?:\|\[([^\]]*)\]\([^)]*\))?>/g,
      (_match, entityType: string, fqn: string, label?: string) =>
        label || getEntityDisplayName(entityType, fqn)
    )
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1")
    .replace(/\s+\n/g, "\n")
    .trim();
}

function decodeFqn(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}
