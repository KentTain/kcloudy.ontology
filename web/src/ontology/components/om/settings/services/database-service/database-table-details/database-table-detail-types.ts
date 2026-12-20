import type {
  JsonPatchOperation,
  OpenMetadataUser,
  SettingsTagLabel,
  TableDetailEntity,
  TableEntity,
  TagLabel,
} from "@/ontology/api/om";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";
import {
  databaseDisplayName,
  entityReferencesText,
  formatCount,
  formatDateTime,
  getCertificationTag,
  getNonSystemTags,
  getTierTag,
  isAbortError,
  searchTotal,
  stripHtml,
  tagLabel,
} from "../database-details/database-detail-types";

export const TABLE_DETAIL_DEFAULT_TAB = "overview" as const;

export const TABLE_DETAIL_TABS = [
  { label: "概览", value: "overview" },
  { label: "列", value: "columns" },
  { label: "活动信息流", value: "activity_feed" },
  { label: "样本数据", value: "sample_data" },
  { label: "查询", value: "table_queries" },
  // { label: "数据观测", value: "profiler" },
  // 批2 已回挂：血缘组件族迁入（批3 知识图谱仍摘除）
  { label: "血缘关系", value: "lineage" },
  // T18 映射与推荐（挂资产详情语义 Tab，权限门控在 semanticEnabled）
  { label: "语义", value: "semantic" },
  // { label: "知识图谱", value: "knowledge_graph" },
  { label: "指标", value: "metrics" },
  { label: "合同", value: "contract" },
  { label: "自定义属性", value: "custom_properties" },
] as const;

export type DatabaseTableDetailTab = (typeof TABLE_DETAIL_TABS)[number]["value"];

export interface DatabaseTableDetailPermissions {
  Delete: boolean;
  EditAll: boolean;
  EditCertification: boolean;
  EditCustomFields: boolean;
  EditDescription: boolean;
  EditDisplayName: boolean;
  EditDomain: boolean;
  EditGlossaryTerms: boolean;
  EditLineage: boolean;
  EditOwners: boolean;
  EditSampleData: boolean;
  EditTags: boolean;
  EditTier: boolean;
  Follow: boolean;
  knowledgeGraph: boolean;
  Restore: boolean;
  ViewAll: boolean;
  ViewBasic: boolean;
  ViewCustomFields: boolean;
  ViewDataProfile: boolean;
  ViewQueries: boolean;
  ViewSampleData: boolean;
  ViewTests: boolean;
  ViewUsage: boolean;
}

export function resolveDatabaseTableDetailPermissions(
  table: TableDetailEntity | undefined,
  currentUser?: OpenMetadataUser
): DatabaseTableDetailPermissions {
  const admin = isAdminUser(currentUser);
  const authenticated = Boolean(currentUser);
  const editable = admin && !table?.deleted;

  return {
    Delete: admin && !table?.deleted,
    EditAll: editable,
    EditCertification: editable,
    EditCustomFields: editable,
    EditDescription: editable,
    EditDisplayName: editable,
    EditDomain: editable,
    EditGlossaryTerms: editable,
    EditLineage: editable,
    EditOwners: editable,
    EditSampleData: editable,
    EditTags: editable,
    EditTier: editable,
    Follow: authenticated,
    knowledgeGraph: authenticated,
    Restore: admin && Boolean(table?.deleted),
    ViewAll: authenticated,
    ViewBasic: authenticated,
    ViewCustomFields: authenticated,
    ViewDataProfile: authenticated,
    ViewQueries: authenticated,
    ViewSampleData: authenticated,
    ViewTests: authenticated,
    ViewUsage: authenticated,
  };
}

export function isDatabaseTableDetailTab(value: unknown): value is DatabaseTableDetailTab {
  return TABLE_DETAIL_TABS.some((tab) => tab.value === value);
}

export function visibleDatabaseTableDetailTabs(
  permissions: DatabaseTableDetailPermissions,
  rdfEnabled: boolean,
  semanticEnabled = false
) {
  return TABLE_DETAIL_TABS.filter((tab) => {
    if (tab.value === "custom_properties") {
      return permissions.ViewCustomFields;
    }
    if (tab.value === ("knowledge_graph" as string)) {
      return rdfEnabled;
    }
    if (tab.value === "semantic") {
      return semanticEnabled;
    }
    return true;
  });
}

export function buildTableReplacePatch(
  source: TableEntity,
  path: keyof Pick<TableEntity, "description" | "displayName">,
  value: unknown
): JsonPatchOperation[] {
  const currentValue = source[path];
  const pointer = `/${path}`;

  if (value === undefined || value === null || value === "") {
    return currentValue === undefined ? [] : [{ op: "remove", path: pointer }];
  }

  return [
    {
      op: currentValue === undefined ? "add" : "replace",
      path: pointer,
      value,
    },
  ];
}

export function buildTableArrayReplacePatch(
  path: keyof Pick<TableDetailEntity, "owners" | "domains" | "dataProducts" | "tags">,
  value: unknown[]
): JsonPatchOperation[] {
  return [
    {
      op: "replace",
      path: `/${path}`,
      value,
    },
  ];
}

export function normalizeTableTagLabel(
  tag?: SettingsTagLabel | TagLabel | null
): TagLabel | undefined {
  if (!tag) {
    return undefined;
  }

  const tagFQN = tag.tagFQN || tag.name || tag.displayName;
  if (!tagFQN) {
    return undefined;
  }

  return {
    description: tag.description,
    displayName: tag.displayName,
    labelType: tag.labelType,
    name: tag.name,
    source: tag.source,
    state: tag.state,
    style: tag.style as TagLabel["style"],
    tagFQN,
  };
}

export function normalizeTableTagLabels(
  tags?: Array<SettingsTagLabel | TagLabel | null | undefined>
): TagLabel[] {
  return (tags ?? [])
    .map((tag) => normalizeTableTagLabel(tag))
    .filter((tag): tag is TagLabel => Boolean(tag));
}

export function buildTablePath(
  table?: TableDetailEntity | TableEntity,
  tab?: DatabaseTableDetailTab
) {
  const fqn = table?.fullyQualifiedName || table?.name;
  if (!fqn) {
    return "/ontology/database-table";
  }
  const path = `/ontology/database-table/${encodeURIComponent(fqn)}`;
  return tab && tab !== TABLE_DETAIL_DEFAULT_TAB ? `${path}?detailTab=${tab}` : path;
}

export function tableDisplayName(entity?: {
  displayName?: string;
  fullyQualifiedName?: string;
  name?: string;
}) {
  return databaseDisplayName(entity);
}

export function tableOwnersText(values?: TableDetailEntity["owners"]) {
  return entityReferencesText(values);
}

export function tableTagsText(table?: TableDetailEntity) {
  return getClassificationTags(table).map(tagLabel).join(", ") || "-";
}

export function tableGlossaryTermsText(table?: TableDetailEntity) {
  return getGlossaryTags(table).map(tagLabel).join(", ") || "-";
}

export function tableTierLabel(table?: TableDetailEntity) {
  const tag = getTierTag(table?.tags);
  return tag ? tagLabel(tag) : "";
}

export function tableCertificationLabel(table?: TableDetailEntity) {
  const tag = getTableCertificationTag(table);
  return tag ? tagLabel(tag) : "";
}

export {
  databaseDisplayName,
  formatCount,
  formatDateTime,
  getCertificationTag,
  getClassificationTags,
  getGlossaryTags,
  getNonSystemTags,
  getTierTag,
  isAbortError,
  searchTotal,
  stripHtml,
  tagLabel,
};

export function getTableCertificationTag(table?: TableDetailEntity) {
  return (
    normalizeTableTagLabel(table?.certification?.tagLabel) ??
    normalizeTableTagLabel(getCertificationTag(table?.tags)) ??
    normalizeTableTagLabel(findLooseCertificationTag(table?.tags))
  );
}

function getClassificationTags(table?: TableDetailEntity) {
  return getNonSystemTags(table?.tags).filter((tag) => tag.source !== "Glossary");
}

function getGlossaryTags(table?: TableDetailEntity) {
  return (table?.tags ?? []).filter((tag) => tag.source === "Glossary");
}

function findLooseCertificationTag(tags?: TableDetailEntity["tags"]) {
  return (tags ?? []).find((tag) => {
    const source = tag.source?.toLowerCase();
    if (source === "certification") {
      return true;
    }
    const candidate = (tag.tagFQN || tag.name || tag.displayName || "").toLowerCase();
    return candidate.startsWith("certification.");
  });
}
