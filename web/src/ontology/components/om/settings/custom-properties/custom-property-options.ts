export interface CustomPropertyEntityOption {
  description: string;
  entityType: string;
  label: string;
  tabKey: string;
}

export interface CustomPropertySelectOption<T extends string = string> {
  label: string;
  value: T;
}

export const customPropertyEntityOptions: CustomPropertyEntityOption[] = [
  {
    description: "为 API集合 添加自定义属性以满足您的组织需求",
    entityType: "apiCollection",
    label: "API集合",
    tabKey: "api-collections",
  },
  {
    description: "为 API端点 添加自定义属性以满足您的组织需求",
    entityType: "apiEndpoint",
    label: "API端点",
    tabKey: "api-endpoints",
  },
  {
    description: "为数据产品添加自定义属性以满足您的组织需求",
    entityType: "dataProduct",
    label: "数据产品",
    tabKey: "data-product",
  },
  {
    description: "为仪表板数据模型添加自定义属性以满足您的组织需求",
    entityType: "dashboardDataModel",
    label: "仪表板数据模型",
    tabKey: "dashboard-data-model",
  },
  {
    description: "为数据库添加自定义属性以满足您的组织需求",
    entityType: "database",
    label: "数据库",
    tabKey: "database",
  },
  {
    description: "为数据库结构添加自定义属性以满足您的组织需求",
    entityType: "databaseSchema",
    label: "数据库结构",
    tabKey: "database-schema",
  },
  {
    description: "为指标添加自定义属性以满足您的组织需求",
    entityType: "metric",
    label: "指标",
    tabKey: "metric",
  },
  {
    description: "为数据表添加自定义属性以满足您的组织需求",
    entityType: "table",
    label: "数据表",
    tabKey: "table",
  },
  {
    description: "为存储过程添加自定义属性以满足您的组织需求",
    entityType: "storedProcedure",
    label: "存储过程",
    tabKey: "stored-procedures",
  },
  {
    description: "为仪表板添加自定义属性以满足您的组织需求",
    entityType: "dashboard",
    label: "仪表板",
    tabKey: "dashboard",
  },
  {
    description: "为工作流添加自定义属性以满足您的组织需求",
    entityType: "pipeline",
    label: "工作流",
    tabKey: "pipeline",
  },
  {
    description: "为消息主题添加自定义属性以满足您的组织需求",
    entityType: "topic",
    label: "消息主题",
    tabKey: "topic",
  },
  {
    description: "为存储容器添加自定义属性以满足您的组织需求",
    entityType: "container",
    label: "存储容器",
    tabKey: "container",
  },
  {
    description: "为机器学习模型添加自定义属性以满足您的组织需求",
    entityType: "mlmodel",
    label: "机器学习模型",
    tabKey: "ml-model",
  },
  {
    description: "为搜索索引添加自定义属性以满足您的组织需求",
    entityType: "searchIndex",
    label: "搜索索引",
    tabKey: "search-index",
  },
  {
    description: "为表格和仪表板数据模型中的列级定义自定义属性。",
    entityType: "tableColumn",
    label: "列",
    tabKey: "column",
  },
  {
    description: "为术语添加自定义属性以满足您的组织需求",
    entityType: "glossaryTerm",
    label: "术语",
    tabKey: "glossary-term",
  },
  {
    description: "为域添加自定义属性以满足您的组织需求",
    entityType: "domain",
    label: "域",
    tabKey: "domain",
  },
  {
    description: "为图表添加自定义属性以满足您的组织需求",
    entityType: "chart",
    label: "图表",
    tabKey: "chart",
  },
  {
    description: "为目录添加自定义属性以满足您的组织需求",
    entityType: "directory",
    label: "目录",
    tabKey: "directory",
  },
  {
    description: "为文件添加自定义属性以满足您的组织需求",
    entityType: "file",
    label: "文件",
    tabKey: "file",
  },
  {
    description: "为电子表格添加自定义属性以满足您的组织需求",
    entityType: "spreadsheet",
    label: "电子表格",
    tabKey: "spreadsheet",
  },
  {
    description: "为工作表添加自定义属性以满足您的组织需求",
    entityType: "worksheet",
    label: "工作表",
    tabKey: "worksheet",
  },
];

export const PROPERTY_TYPES_WITH_FORMAT = ["date-cp", "dateTime-cp", "time-cp"];

export const PROPERTY_TYPES_WITH_ENTITY_REFERENCE = ["entityReference", "entityReferenceList"];

export const TABLE_TYPE_CUSTOM_PROPERTY = "table-cp";

export const SUPPORTED_FORMAT_MAP: Record<string, string[]> = {
  "date-cp": [
    "yyyy-MM-dd",
    "dd MMM yyyy",
    "MM/dd/yyyy",
    "dd/MM/yyyy",
    "dd-MM-yyyy",
    "yyyyDDD",
    "d MMMM yyyy",
  ],
  "dateTime-cp": [
    "MMM dd HH:mm:ss yyyy",
    "yyyy-MM-dd HH:mm:ss",
    "MM/dd/yyyy HH:mm:ss",
    "dd/MM/yyyy HH:mm:ss",
    "dd-MM-yyyy HH:mm:ss",
    "yyyy-MM-dd HH:mm:ss.SSS",
    "yyyy-MM-dd HH:mm:ss.SSSSSS",
    "dd MMMM yyyy HH:mm:ss",
  ],
  "time-cp": ["HH:mm:ss"],
};

export const entityReferenceOptions: CustomPropertySelectOption[] = [
  { label: "Table", value: "table" },
  { label: "Stored Procedure", value: "storedProcedure" },
  { label: "Database Schema", value: "databaseSchema" },
  { label: "Database", value: "database" },
  { label: "Dashboard", value: "dashboard" },
  { label: "Dashboard DataModel", value: "dashboardDataModel" },
  { label: "Pipeline", value: "pipeline" },
  { label: "Topic", value: "topic" },
  { label: "Container", value: "container" },
  { label: "Search Index", value: "searchIndex" },
  { label: "MLmodel", value: "mlmodel" },
  { label: "Glossary Term", value: "glossaryTerm" },
  { label: "Tag", value: "tag" },
  { label: "User", value: "user" },
  { label: "Team", value: "team" },
  { label: "Metric", value: "metric" },
];

export function getCustomPropertyEntityOption(tabKey: string) {
  return customPropertyEntityOptions.find((option) => option.tabKey === tabKey);
}
