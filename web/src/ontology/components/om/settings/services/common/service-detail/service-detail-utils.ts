import {
  BarChart3Icon,
  FileTextIcon,
  GaugeIcon,
  GitBranchIcon,
  type LucideIcon,
  TagsIcon,
  WorkflowIcon,
} from "lucide-vue-next";

import type {
  DatabaseAssetEntity,
  IngestionPipelineEntity,
  PipelineStatus,
  ServiceCategory,
  ServiceEntity,
  SettingsEntityReference,
  SettingsTagLabel,
} from "@/ontology/api/om";
import { getConnectionSchema } from "@/ontology/components/om/settings/services/connection-schema-utils";

export const SERVICE_DETAIL_TABS = [
  { label: "概览", value: "insights" },
  { label: "数据库", value: "databases" },
  { label: "代理", value: "agents" },
  { label: "连接", value: "connection" },
] as const;

export type ServiceAssetTab =
  | "apiCollections"
  | "containers"
  | "databases"
  | "dashboards"
  | "directories"
  | "mlModels"
  | "pipelines"
  | "searchIndexes"
  | "syncAssets"
  | "topics";
export type ServiceDetailTab = ServiceAssetTab | "agents" | "connection" | "insights";

const ASSET_TAB_DEFAULT_LABELS: Record<ServiceAssetTab, string> = {
  apiCollections: "API 集合",
  containers: "容器",
  databases: "数据库",
  dashboards: "仪表板",
  directories: "目录",
  mlModels: "模型",
  pipelines: "管线",
  searchIndexes: "搜索索引",
  syncAssets: "同步资产",
  topics: "主题",
};

export const DATABASE_SERVICE_FIELDS = "owners,tags,followers,dataProducts,domains";
export const DATABASE_ASSET_FIELDS =
  "owners,tags,followers,domains,dataProducts,usageSummary,certification";
export const INGESTION_PIPELINE_FIELDS =
  "owners,pipelineStatuses,sourceConfig,loggerLevel,processingEngine";

export const API_COLLECTION_FIELDS = "owners,tags,domains,dataProducts,certification,apiEndpoints";

export const SERVICE_AGENT_TYPES: Array<{
  capability: string[];
  icon: LucideIcon;
  label: string;
  value: string;
}> = [
  {
    capability: ["supportsMetadataExtraction"],
    icon: FileTextIcon,
    label: "元数据",
    value: "metadata",
  },
  {
    capability: ["supportsUsageExtraction"],
    icon: BarChart3Icon,
    label: "使用率",
    value: "usage",
  },
  {
    capability: ["supportsLineageExtraction", "supportsViewLineageExtraction"],
    icon: GitBranchIcon,
    label: "血缘关系",
    value: "lineage",
  },
  {
    capability: ["supportsProfiler"],
    icon: GaugeIcon,
    label: "分析器",
    value: "profiler",
  },
  {
    capability: ["supportsProfiler"],
    icon: TagsIcon,
    label: "自动分类",
    value: "autoClassification",
  },
  {
    capability: ["supportsDBTExtraction"],
    icon: WorkflowIcon,
    label: "dbt",
    value: "dbt",
  },
];

export function serviceDetailTabs(
  assetTab: ServiceAssetTab = "databases",
  assetLabel: string = ASSET_TAB_DEFAULT_LABELS[assetTab]
) {
  return [
    { label: "概览", value: "insights" as const },
    { label: assetLabel, value: assetTab },
    { label: "代理", value: "agents" as const },
    { label: "连接", value: "connection" as const },
  ];
}

export function serviceEntityTypeForCategory(serviceCategory: ServiceCategory) {
  return serviceCategory.endsWith("s") ? serviceCategory.slice(0, -1) : serviceCategory;
}

export function getSupportedServiceAgentTypes(
  serviceCategory: ServiceCategory,
  service: ServiceEntity,
  pipelines: IngestionPipelineEntity[] = []
) {
  const schema = service.serviceType
    ? getConnectionSchema(serviceCategory, service.serviceType)
    : undefined;
  const config = service.connection?.config ?? {};
  const existingUsage = pipelines.some((pipeline) => pipeline.pipelineType === "usage");

  return SERVICE_AGENT_TYPES.filter((agentType) => {
    if (serviceCategory === "apiServices" && agentType.value !== "metadata") {
      return false;
    }
    if (agentType.value === "usage" && existingUsage) {
      return false;
    }
    if (!schema) {
      return serviceCategory !== "apiServices";
    }

    return agentType.capability.some((capability) => {
      if (Object.hasOwn(config, capability)) {
        return config[capability] === true;
      }
      const property = schema.properties?.[capability];
      return property?.default === true || property?.const === true || property?.type === "boolean";
    });
  });
}

export function serviceDisplayName(entity?: {
  displayName?: string;
  fullyQualifiedName?: string;
  name?: string;
}) {
  return entity?.displayName || entity?.name || entity?.fullyQualifiedName || "-";
}

export function entityReferencesText(values?: SettingsEntityReference[]) {
  return values?.length ? values.map((item) => serviceDisplayName(item)).join(", ") : "-";
}

export function stripHtml(value?: string) {
  return (
    value
      ?.replace(/<[^>]*>/g, " ")
      .replace(/\s+/g, " ")
      .trim() ?? ""
  );
}

export function getTierTag(tags?: SettingsTagLabel[]) {
  return (tags ?? []).find((tag) => tag.tagFQN?.startsWith("Tier."));
}

export function getCertificationTag(tags?: SettingsTagLabel[]) {
  return (tags ?? []).find((tag) => tag.tagFQN?.toLowerCase().startsWith("certification."));
}

export function getNonSystemTags(tags?: SettingsTagLabel[]) {
  return (tags ?? []).filter(
    (tag) =>
      !tag.tagFQN?.startsWith("Tier.") && !tag.tagFQN?.toLowerCase().startsWith("certification.")
  );
}

export function tagLabel(tag?: SettingsTagLabel) {
  if (!tag) {
    return "-";
  }
  return tag.displayName || tag.name || tag.tagFQN || "-";
}

export function rowKey(entity: ServiceEntity | DatabaseAssetEntity | IngestionPipelineEntity) {
  return entity.fullyQualifiedName || entity.id || entity.name;
}

export function latestRunFromPipeline(pipeline: IngestionPipelineEntity) {
  return pipeline.pipelineStatuses;
}

export function latestRunFromHistory(runs?: PipelineStatus[]) {
  return runs?.length ? [...runs].sort(sortByTimestamp).at(-1) : undefined;
}

export function normalizeRunHistory(runs?: PipelineStatus[]) {
  return [...(runs ?? [])].sort(sortByTimestamp).slice(-5);
}

function sortByTimestamp(a: PipelineStatus, b: PipelineStatus) {
  return (a.timestamp ?? a.startDate ?? 0) - (b.timestamp ?? b.startDate ?? 0);
}

export function searchTotal(total: number | { value?: number } | undefined) {
  if (typeof total === "number") {
    return total;
  }
  return total?.value ?? 0;
}

export function isAbortError(error: unknown) {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && (error.name === "AbortError" || /aborted/i.test(error.message)))
  );
}

export function buildServiceNameQueryFilter(serviceFqn: string) {
  return {
    query: {
      bool: {
        must: [
          {
            term: {
              "service.fullyQualifiedName.keyword": serviceFqn,
            },
          },
        ],
      },
    },
  };
}

export function buildDatabaseSearchQueryFilter(serviceFqn: string, searchTerm: string) {
  const must: unknown[] = [
    {
      term: {
        "service.fullyQualifiedName.keyword": serviceFqn,
      },
    },
  ];
  const term = searchTerm.trim();
  if (term) {
    must.push({
      multi_match: {
        fields: ["name", "displayName", "fullyQualifiedName"],
        query: term,
        type: "phrase_prefix",
      },
    });
  }
  return { query: { bool: { must } } };
}

export function buildServiceAssetSearchQueryFilter(serviceFqn: string, searchTerm: string) {
  const must: unknown[] = [
    {
      term: {
        "service.fullyQualifiedName.keyword": serviceFqn,
      },
    },
  ];
  const term = searchTerm.trim();
  if (term) {
    must.push({
      multi_match: {
        fields: ["name", "displayName", "fullyQualifiedName"],
        query: term,
        type: "phrase_prefix",
      },
    });
  }
  return { query: { bool: { must } } };
}

export function encodeFqnRouteParam(value: string) {
  return encodeURIComponent(value);
}

export function decodeFqnRouteParam(value: unknown) {
  const raw = Array.isArray(value) ? value.join("/") : String(value ?? "");
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

export function formatDateTime(value?: number) {
  if (!value) {
    return "-";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function formatCount(value?: number) {
  return new Intl.NumberFormat("zh-CN", {
    maximumFractionDigits: 1,
    notation: Number(value ?? 0) >= 10000 ? "compact" : "standard",
  }).format(value ?? 0);
}
