/**
 * 通用资产登记向导配置注册表（C14 D5：五类资产前端配置驱动，后端零改动）
 *
 * 每类 = 父服务集合（位置步 listServices 源）+ POST 目标集合 + OM 特有
 * 字段面（提交 body camelCase 保真透传，与后端 CreateXxx Schema 对齐）。
 * table（列编辑器耦合 tables/new）与 query（无父容器）刻意不在册——
 * getAssetWizardConfig 返回 undefined 时页面走未支持类型引导。
 */

/** 特有字段定义（信息步动态渲染 + 预览步回显；key 为提交 body 键） */
export interface AssetWizardFieldDef {
  key: string;
  label: string;
  required?: boolean;
  placeholder?: string;
  /** number 输入提交时转 Number，textarea 多行 */
  type?: "text" | "number" | "textarea";
}

export interface AssetWizardConfig {
  /** 实体类型键（详情路由 /entities/{entityType}/{fqn} 同源） */
  entityType: string;
  /** 展示名（页面标题/选项标签） */
  label: string;
  /** POST 目标集合（既有工厂路由 POST /{collection}） */
  collection: string;
  /** 父服务集合（位置步数据源，listServices(parentCollection)） */
  parentCollection: string;
  /** 父服务展示名（位置步标题「选择{父展示名}」） */
  parentLabel: string;
  /** 类型特有字段（name/displayName/description 为公共字段不在列） */
  fields: AssetWizardFieldDef[];
}

/** 首批五类（设计 D5）：字段面 = 后端 CreateXxx Schema 的强类型键子集 */
export const ASSET_WIZARD_REGISTRY: Record<string, AssetWizardConfig> = {
  dashboard: {
    entityType: "dashboard",
    label: "看板",
    collection: "dashboards",
    parentCollection: "dashboardServices",
    parentLabel: "看板服务",
    fields: [],
  },
  topic: {
    entityType: "topic",
    label: "消息主题",
    collection: "topics",
    parentCollection: "messagingServices",
    parentLabel: "消息服务",
    fields: [
      { key: "partitions", label: "分区数", type: "number", placeholder: "3" },
      {
        key: "schemaText",
        label: "Schema 文本",
        type: "textarea",
        placeholder: "消息体结构（JSON/Avro）",
      },
      { key: "messageType", label: "消息类型", placeholder: "JSON" },
    ],
  },
  chart: {
    entityType: "chart",
    label: "图表",
    collection: "charts",
    parentCollection: "dashboardServices",
    parentLabel: "看板服务",
    fields: [
      { key: "chartType", label: "图表类型", placeholder: "Line" },
      { key: "sourceUrl", label: "来源地址", placeholder: "https://…" },
    ],
  },
  mlmodel: {
    entityType: "mlmodel",
    label: "机器学习模型",
    collection: "mlmodels",
    parentCollection: "mlmodelServices",
    parentLabel: "机器学习服务",
    fields: [
      // 后端 MlModelCreate.algorithm 必填
      { key: "algorithm", label: "算法", required: true, placeholder: "RandomForest" },
      { key: "target", label: "预测目标", placeholder: "label" },
    ],
  },
  container: {
    entityType: "container",
    label: "存储容器",
    collection: "containers",
    parentCollection: "storageServices",
    parentLabel: "存储服务",
    fields: [
      { key: "prefix", label: "对象前缀", placeholder: "data/" },
      { key: "fileFormats", label: "文件格式", placeholder: "csv, parquet" },
    ],
  },
};

/** 未注册类型（table/query 等）返回 undefined，页面据此走引导空态 */
export function getAssetWizardConfig(entityType: string): AssetWizardConfig | undefined {
  return ASSET_WIZARD_REGISTRY[entityType];
}

export function isAssetWizardSupported(entityType: string): boolean {
  return entityType in ASSET_WIZARD_REGISTRY;
}
