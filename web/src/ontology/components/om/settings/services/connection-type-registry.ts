/**
 * 连接库类型注册表（左树右内容骨架的类型层配置）
 *
 * 基于 serviceCategoryOptions 声明每个服务类型在连接库树中的行为配置：
 * - 第一层固定类型节点（过滤 security，与 connections 页现口径一致）
 * - addable：类型节点行尾「＋新增服务」；无服务集合的类型（数据观测）不可加
 * - assetChain：树第 3 层起的资产链（类型节点→服务→资产…），全类型登记
 *   （CR-20261111-02）；链首层列表按 ?service= 过滤、子层按 ?parent= 过滤
 *   （后端资产族「FQN 直接子级」过滤，元数据/数据观测为空链）
 *
 * 节点 id 统一编码 `kind::value` 进 ?node= 查询参数：
 * - `type::{tab}` 类型节点（tab 即 SettingsServiceTab）
 * - `service::{fqn}` 服务节点（类型归属由 ?type= 承载）
 * - `{entityType}::{fqn}` 资产节点（database/topic/dashboard/apiCollection…）
 */

import type { LucideIcon } from "lucide-vue-next";

import type { ServiceCategory, SettingsServiceTab } from "@/ontology/api/om";
import { type ServiceCategoryOption, serviceCategoryOptions } from "./services-options";

/** 资产链一步：树中该层资产的列表集合与展示配置 */
export interface ConnectionAssetChainStep {
  /** 实体类型（= 节点 kind + 后端 spec 归属 + 列表过滤归属） */
  entityType: string;
  /** REST 集合段（列表 API 路径 /ontology/api/v1/{collection}） */
  collection: string;
  /** 树节点与路径条展示名 */
  label: string;
  /** 详情路由 entityType（/ontology/entities/{detailType}/{fqn}）；缺省同 entityType */
  detailType?: string;
}

/** 单个服务类型的树行为配置 */
export interface ConnectionTypeConfig {
  tab: SettingsServiceTab;
  label: string;
  description: string;
  icon: LucideIcon;
  /** 服务集合（listServices 路径段）；数据观测无服务集合为 undefined */
  serviceCategory?: ServiceCategory;
  /** 类型节点行尾「＋新增服务」；无服务集合的类型（数据观测）为 false */
  addable: boolean;
  /** 资产链；元数据（同步通道无独立资产面）与数据观测（无服务集合）为空链 */
  assetChain: ConnectionAssetChainStep[];
}

const ASSET_CHAINS: Partial<Record<SettingsServiceTab, ConnectionAssetChainStep[]>> = {
  databases: [
    { entityType: "database", collection: "databases", label: "数据库" },
    { entityType: "databaseSchema", collection: "databaseSchemas", label: "数据库结构" },
    { entityType: "table", collection: "tables", label: "数据表" },
  ],
  api: [
    { entityType: "apiCollection", collection: "apiCollections", label: "API 集合" },
    { entityType: "apiEndpoint", collection: "apiEndpoints", label: "API 端点" },
  ],
  messaging: [{ entityType: "topic", collection: "topics", label: "主题" }],
  dashboards: [
    // chart 父容器建模为 service（ASSET_PARENT_FIELD，FQN=服务.图表名），
    // 不构成 dashboard 子层——chart 走整页详情看，不入树链
    { entityType: "dashboard", collection: "dashboards", label: "仪表板" },
  ],
  pipelines: [{ entityType: "pipeline", collection: "pipelines", label: "管线" }],
  "ml-models": [
    // 后端 spec/entity_type 为 mlmodel；详情路由沿用 ServiceAssetListTab 的 mlModel 口径
    { entityType: "mlmodel", collection: "mlmodels", label: "模型", detailType: "mlModel" },
  ],
  storages: [{ entityType: "container", collection: "containers", label: "容器" }],
  search: [{ entityType: "searchIndex", collection: "searchIndexes", label: "搜索索引" }],
  drives: [
    { entityType: "directory", collection: "directories", label: "目录" },
    { entityType: "file", collection: "files", label: "文件" },
  ],
  // metadata：外部元数据平台同步通道，无独立资产面（服务详情资产页签呈空态说明）
};

function toTypeConfig(option: ServiceCategoryOption): ConnectionTypeConfig {
  return {
    tab: option.tab,
    label: option.label,
    description: option.description,
    icon: option.icon,
    serviceCategory: option.serviceCategory,
    // 数据观测无服务集合面（仅采集任务列表），不提供新增
    addable: Boolean(option.serviceCategory),
    assetChain: ASSET_CHAINS[option.tab] ?? [],
  };
}

/** 类型注册表（按 serviceCategoryOptions 顺序，security 不出口——无实体面） */
export const connectionTypeConfigs: ConnectionTypeConfig[] = serviceCategoryOptions
  .filter((option) => option.tab !== "security")
  .map(toTypeConfig);

export function connectionTypeConfig(tab: SettingsServiceTab): ConnectionTypeConfig | undefined {
  return connectionTypeConfigs.find((config) => config.tab === tab);
}

/** 资产链步查找（跨类型通用；entityType 为后端 spec 口径） */
export function assetChainStep(entityType: string): ConnectionAssetChainStep | undefined {
  for (const config of connectionTypeConfigs) {
    const step = config.assetChain.find((item) => item.entityType === entityType);
    if (step) {
      return step;
    }
  }
  return undefined;
}

/** 资产链中 entityType 的上一级父参数（链首父为服务，返回 null） */
export function assetChainParent(
  entityType: string
): { parentEntityType: string | null } | undefined {
  for (const config of connectionTypeConfigs) {
    const index = config.assetChain.findIndex((item) => item.entityType === entityType);
    if (index === -1) {
      continue;
    }
    if (index === 0) {
      return { parentEntityType: null };
    }
    return { parentEntityType: config.assetChain[index - 1].entityType };
  }
  return undefined;
}

/** 详情路由 entityType（detailType 缺省同 entityType） */
export function assetDetailType(entityType: string): string {
  return assetChainStep(entityType)?.detailType ?? entityType;
}

// ---------------------------------------------------------------------------
// ?node= 编解码
// ---------------------------------------------------------------------------

/** 全类型资产节点 kind（从注册表资产链派生，二期类型接入无需改此处） */
export const ASSET_NODE_KINDS: readonly string[] = Array.from(
  new Set(
    connectionTypeConfigs.flatMap((config) => config.assetChain.map((step) => step.entityType))
  )
);

export type ConnectionNodeKind = "type" | "service" | (typeof ASSET_NODE_KINDS)[number];

export interface ParsedConnectionNode {
  /** 资产节点实体类型；type/service 节点为 undefined */
  entityType?: string;
  fqn?: string;
  kind: ConnectionNodeKind;
  /** 类型节点专属：SettingsServiceTab */
  tab?: SettingsServiceTab;
}

const KNOWN_ASSET_KINDS: Set<string> = new Set(ASSET_NODE_KINDS);

export function encodeConnectionNode(kind: ConnectionNodeKind, value: string): string {
  return `${kind}::${value}`;
}

/** 解析 ?node= 参数；非法形状/未知 kind 返回 undefined（调用方回落类型节点） */
export function parseConnectionNode(param: string | undefined): ParsedConnectionNode | undefined {
  if (!param) {
    return undefined;
  }
  const separator = param.indexOf("::");
  if (separator <= 0) {
    return undefined;
  }
  const kind = param.slice(0, separator);
  const value = param.slice(separator + 2);
  if (!value) {
    return undefined;
  }
  if (kind === "type") {
    return connectionTypeConfig(value as SettingsServiceTab)
      ? { kind: "type", tab: value as SettingsServiceTab }
      : undefined;
  }
  if (kind === "service" || KNOWN_ASSET_KINDS.has(kind)) {
    return {
      kind: kind as ConnectionNodeKind,
      fqn: value,
      entityType: kind === "service" ? undefined : kind,
    };
  }
  return undefined;
}

// ---------------------------------------------------------------------------
// 树节点负载（ConnectionTree 与骨架页共享）
// ---------------------------------------------------------------------------

export interface ConnectionTreeSource {
  /** 资产链是否还有下层（决定懒加载展开箭头） */
  expandable: boolean;
  /** 资产节点实体类型；type/service 节点为 undefined */
  entityType?: string;
  /** 服务/资产节点 FQN */
  fqn?: string;
  kind: ConnectionNodeKind;
  name: string;
  /** 所属类型（服务/资产节点回溯类型配置） */
  typeTab: SettingsServiceTab;
  /** 服务节点连接器类型（取服务图标） */
  serviceType?: string;
}
