import type {
  DatabaseEntity,
  DatabasePatchPayload,
  JsonPatchOperation,
  OpenMetadataUser,
  SettingsEntityReference,
  SettingsTagLabel,
} from "@/ontology/api/om";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";

export const DATABASE_DETAIL_DEFAULT_TAB = "overview" as const;

export const DATABASE_DETAIL_TABS = [
  { label: "概览", value: "overview" },
  { label: "数据库结构", value: "schemas" },
  { label: "活动信息流", value: "activity_feed" },
  { label: "数据契约", value: "contract" },
  { label: "自定义属性", value: "custom_properties" },
] as const;

export type DatabaseDetailTab = (typeof DATABASE_DETAIL_TABS)[number]["value"];

export interface DatabaseDetailPermissions {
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

export function resolveDatabaseDetailPermissions(
  database: DatabaseEntity | undefined,
  currentUser?: OpenMetadataUser
): DatabaseDetailPermissions {
  const admin = isAdminUser(currentUser);
  const authenticated = Boolean(currentUser);
  const editable = admin && !database?.deleted;

  return {
    Delete: admin && !database?.deleted,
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
    Restore: admin && Boolean(database?.deleted),
    ViewAll: authenticated,
    ViewBasic: authenticated,
    ViewCustomFields: authenticated,
    ViewUsage: authenticated,
  };
}

export function isDatabaseDetailTab(value: unknown): value is DatabaseDetailTab {
  return DATABASE_DETAIL_TABS.some((tab) => tab.value === value);
}

export function visibleDatabaseDetailTabs(permissions: DatabaseDetailPermissions) {
  return DATABASE_DETAIL_TABS.filter(
    (tab) => tab.value !== "custom_properties" || permissions.ViewCustomFields
  );
}

export function buildReplacePatch(
  source: DatabaseEntity,
  path: keyof Pick<DatabaseEntity, "description" | "displayName" | "extension">,
  value: unknown
): DatabasePatchPayload {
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

export function buildEntityReferenceReplacePatch(
  source: DatabaseEntity,
  path: keyof Pick<DatabaseEntity, "owners" | "domains" | "dataProducts">,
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

export function databaseDisplayName(entity?: {
  displayName?: string;
  fullyQualifiedName?: string;
  name?: string;
}) {
  return (
    entity?.displayName?.trim() || entity?.name?.trim() || entity?.fullyQualifiedName?.trim() || "-"
  );
}

export function entityReferencesText(values?: SettingsEntityReference[]) {
  return values?.length ? values.map((item) => databaseDisplayName(item)).join(", ") : "-";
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

export function getDatabaseCertificationTag(database?: DatabaseEntity) {
  return (
    databaseCertificationTag(database?.certification) ??
    getCertificationTag(database?.tags) ??
    findLooseCertificationTag(database?.tags)
  );
}

function databaseCertificationTag(certification?: DatabaseEntity["certification"]) {
  if (certification && "tagLabel" in certification) {
    return certification.tagLabel;
  }
  return certification as SettingsTagLabel | undefined;
}

function findLooseCertificationTag(tags?: DatabaseEntity["tags"]) {
  return (tags ?? []).find((tag) => {
    const source = tag.source?.toLowerCase();
    if (source === "certification") {
      return true;
    }
    const candidate = (tag.tagFQN || tag.name || tag.displayName || "").toLowerCase();
    return candidate.startsWith("certification.");
  });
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

export function buildSchemaQueryFilter(databaseFqn: string, searchTerm: string) {
  const must: unknown[] = [
    {
      term: {
        "database.fullyQualifiedName.keyword": databaseFqn,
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

export function databaseServiceDetailPath(database?: DatabaseEntity) {
  const serviceFqn =
    database?.service?.fullyQualifiedName || database?.service?.name || database?.service?.id;
  return serviceFqn
    ? `/ontology/settings/service/databases/${encodeURIComponent(serviceFqn)}`
    : "/ontology/settings/service/databases";
}
