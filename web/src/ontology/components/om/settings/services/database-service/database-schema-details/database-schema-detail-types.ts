import type {
  DatabaseSchemaCertification,
  DatabaseSchemaEntity,
  DatabaseSchemaPatchPayload,
  FeedCountResponse,
  JsonPatchOperation,
  OpenMetadataUser,
  SettingsEntityReference,
  SettingsTagLabel,
  TableEntity,
  TablePatchPayload,
  TagLabel,
} from "@/ontology/api/om";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";
import type { FeedCounts } from "../../common/activity-feed/EntityActivityFeedTab.vue";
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

export const DATABASE_SCHEMA_DETAIL_DEFAULT_TAB = "overview" as const;

export const DATABASE_SCHEMA_DETAIL_TABS = [
  { label: "概览", value: "overview" },
  { label: "数据表", value: "tables" },
  { label: "存储过程", value: "stored_procedure" },
  { label: "活动信息流", value: "activity_feed" },
  { label: "合同", value: "contract" },
  { label: "自定义属性", value: "custom_properties" },
] as const;

export type DatabaseSchemaDetailTab = (typeof DATABASE_SCHEMA_DETAIL_TABS)[number]["value"];

export interface DatabaseSchemaDetailPermissions {
  Delete: boolean;
  EditAll: boolean;
  EditCertification: boolean;
  EditCustomFields: boolean;
  EditDescription: boolean;
  EditDisplayName: boolean;
  EditDomain: boolean;
  EditGlossaryTerms: boolean;
  EditLineage: boolean;
  EditOwner: boolean;
  EditOwners: boolean;
  EditTags: boolean;
  EditTier: boolean;
  Restore: boolean;
  ViewAll: boolean;
  ViewBasic: boolean;
  ViewCustomFields: boolean;
  ViewUsage: boolean;
}

export function resolveDatabaseSchemaDetailPermissions(
  databaseSchema: DatabaseSchemaEntity | undefined,
  currentUser?: OpenMetadataUser
): DatabaseSchemaDetailPermissions {
  const admin = isAdminUser(currentUser);
  const authenticated = Boolean(currentUser);
  const editable = admin && !databaseSchema?.deleted;

  return {
    Delete: admin && !databaseSchema?.deleted,
    EditAll: editable,
    EditCertification: editable,
    EditCustomFields: editable,
    EditDescription: editable,
    EditDisplayName: editable,
    EditDomain: editable,
    EditGlossaryTerms: editable,
    EditLineage: editable,
    EditOwner: editable,
    EditOwners: editable,
    EditTags: editable,
    EditTier: editable,
    Restore: admin && Boolean(databaseSchema?.deleted),
    ViewAll: authenticated,
    ViewBasic: authenticated,
    ViewCustomFields: authenticated,
    ViewUsage: authenticated,
  };
}

export function isDatabaseSchemaDetailTab(value: unknown): value is DatabaseSchemaDetailTab {
  return DATABASE_SCHEMA_DETAIL_TABS.some((tab) => tab.value === value);
}

export function visibleDatabaseSchemaDetailTabs(permissions: DatabaseSchemaDetailPermissions) {
  return DATABASE_SCHEMA_DETAIL_TABS.filter(
    (tab) => tab.value !== "custom_properties" || permissions.ViewCustomFields
  );
}

export function buildDatabaseSchemaReplacePatch(
  source: DatabaseSchemaEntity,
  path: keyof Pick<DatabaseSchemaEntity, "description" | "displayName" | "extension">,
  value: unknown
): DatabaseSchemaPatchPayload {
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

export function buildTableReplacePatch(
  source: TableEntity,
  path: keyof Pick<TableEntity, "description" | "displayName">,
  value: unknown
): TablePatchPayload {
  const currentValue = source[path];

  if (value === undefined || value === null || value === "") {
    return currentValue === undefined ? [] : [{ op: "remove", path: `/${path}` }];
  }

  return [
    {
      op: currentValue === undefined ? "add" : "replace",
      path: `/${path}`,
      value,
    },
  ];
}

export function buildDatabaseSchemaEntityReferenceReplacePatch(
  source: DatabaseSchemaEntity,
  path: keyof Pick<DatabaseSchemaEntity, "owners" | "domains" | "dataProducts">,
  value: SettingsEntityReference[]
): JsonPatchOperation[] {
  const currentValue = source[path];
  return [
    {
      op: currentValue === undefined ? "add" : "replace",
      path: `/${path}`,
      value,
    },
  ];
}

export function databaseSchemaDisplayName(entity?: {
  displayName?: string;
  fullyQualifiedName?: string;
  name?: string;
}) {
  return databaseDisplayName(entity);
}

export function databaseSchemaDetailPath(databaseSchema?: DatabaseSchemaEntity) {
  const fqn = databaseSchema?.fullyQualifiedName || databaseSchema?.name;
  return fqn ? `/ontology/database-schema/${encodeURIComponent(fqn)}` : "/ontology/database-schema";
}

export function databaseDetailPathFromSchema(databaseSchema?: DatabaseSchemaEntity) {
  const databaseFqn =
    databaseSchema?.database?.fullyQualifiedName ||
    databaseSchema?.database?.name ||
    databaseSchema?.database?.id;
  return databaseFqn ? `/ontology/database/${encodeURIComponent(databaseFqn)}` : undefined;
}

export function databaseSchemaServiceDetailPath(databaseSchema?: DatabaseSchemaEntity) {
  const serviceFqn =
    databaseSchema?.service?.fullyQualifiedName ||
    databaseSchema?.service?.name ||
    databaseSchema?.service?.id;
  return serviceFqn
    ? `/ontology/settings/service/databases/${encodeURIComponent(serviceFqn)}`
    : "/ontology/settings/service/databases";
}

export function tableDetailPath(table?: TableEntity) {
  const fqn = table?.fullyQualifiedName || table?.name;
  return fqn ? `/ontology/database-table/${encodeURIComponent(fqn)}` : "#";
}

export function normalizeDatabaseSchemaTagLabel(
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

export function normalizeDatabaseSchemaTagLabels(
  tags?: Array<SettingsTagLabel | TagLabel | null | undefined>
): TagLabel[] {
  return (tags ?? [])
    .map((tag) => normalizeDatabaseSchemaTagLabel(tag))
    .filter((tag): tag is TagLabel => Boolean(tag));
}

export function getDatabaseSchemaCertificationTag(databaseSchema?: DatabaseSchemaEntity) {
  return (
    normalizeDatabaseSchemaTagLabel(
      databaseSchemaCertificationTag(databaseSchema?.certification)
    ) ??
    normalizeDatabaseSchemaTagLabel(getCertificationTag(databaseSchema?.tags)) ??
    normalizeDatabaseSchemaTagLabel(findLooseCertificationTag(databaseSchema?.tags))
  );
}

function databaseSchemaCertificationTag(
  certification?: DatabaseSchemaCertification | SettingsTagLabel
): SettingsTagLabel | undefined {
  if (certification && "tagLabel" in certification) {
    return certification.tagLabel;
  }
  return certification as SettingsTagLabel | undefined;
}

function findLooseCertificationTag(tags?: DatabaseSchemaEntity["tags"]) {
  return (tags ?? []).find((tag) => {
    const source = tag.source?.toLowerCase();
    if (source === "certification") {
      return true;
    }
    const candidate = (tag.tagFQN || tag.name || tag.displayName || "").toLowerCase();
    return candidate.startsWith("certification.");
  });
}

export function storedProcedureDetailPath(fqn?: string) {
  return fqn ? `/ontology/explore?entity=storedProcedure&fqn=${encodeURIComponent(fqn)}` : "#";
}

export function buildDatabaseSchemaAssetQueryFilter(databaseSchemaFqn: string, searchTerm: string) {
  const must: unknown[] = [
    {
      term: {
        "databaseSchema.fullyQualifiedName.keyword": databaseSchemaFqn,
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

export function emptyFeedCounts(): FeedCounts {
  return {
    closedTaskCount: 0,
    conversationCount: 0,
    mentionCount: 0,
    openTaskCount: 0,
    totalCount: 0,
    totalTasksCount: 0,
  };
}

export function normalizeFeedCounts(response: FeedCountResponse): FeedCounts {
  const items = response.data?.length ? response.data : [response];
  return items.reduce((acc, item) => {
    const conversationCount = acc.conversationCount + (item.conversationCount ?? 0);
    const totalTasksCount =
      acc.totalTasksCount + (item.totalTasksCount ?? item.totalTaskCount ?? 0);
    const openTaskCount = acc.openTaskCount + (item.openTaskCount ?? 0);
    const closedTaskCount = acc.closedTaskCount + (item.closedTaskCount ?? 0);
    const mentionCount = acc.mentionCount + (item.mentionCount ?? 0);
    return {
      closedTaskCount,
      conversationCount,
      mentionCount,
      openTaskCount,
      totalCount:
        item.totalCount ?? item.total ?? item.count ?? conversationCount + totalTasksCount,
      totalTasksCount,
    };
  }, emptyFeedCounts());
}

export type { SettingsEntityReference, SettingsTagLabel };
export {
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
};
