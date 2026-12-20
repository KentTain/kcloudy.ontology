import type {
  EntityReference,
  JsonPatchOperation,
  Metric,
  OpenMetadataUser,
  TagLabel,
} from "@/ontology/api/om";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";

export const METRIC_DETAIL_DEFAULT_TAB = "overview" as const;

export const METRIC_DETAIL_TABS = [
  { label: "概览", value: "overview" },
  { label: "表达", value: "expression" },
  { label: "资产", value: "assets" },
  { label: "健康度", value: "observability" },
  { label: "活动信息流", value: "activity_feed" },
  { label: "血缘关系", value: "lineage" },
  { label: "自定义属性", value: "custom_properties" },
] as const;

export type MetricDetailTab = (typeof METRIC_DETAIL_TABS)[number]["value"];

export interface MetricDetailPermissions {
  Delete: boolean;
  EditAll: boolean;
  EditCustomFields: boolean;
  EditDescription: boolean;
  EditDisplayName: boolean;
  EditLineage: boolean;
  EditOwners: boolean;
  EditTags: boolean;
  Restore: boolean;
  ViewAll: boolean;
  ViewBasic: boolean;
  ViewCustomFields: boolean;
}

export function resolveMetricDetailPermissions(
  metric: Metric | undefined,
  currentUser?: OpenMetadataUser
): MetricDetailPermissions {
  const admin = isAdminUser(currentUser);
  const authenticated = Boolean(currentUser);
  const editable = authenticated && !metric?.deleted;

  return {
    Delete: admin && !metric?.deleted,
    EditAll: editable,
    EditCustomFields: editable,
    EditDescription: editable,
    EditDisplayName: editable,
    EditLineage: editable,
    EditOwners: editable,
    EditTags: editable,
    Restore: admin && Boolean(metric?.deleted),
    ViewAll: authenticated,
    ViewBasic: authenticated,
    ViewCustomFields: authenticated,
  };
}

export function isMetricDetailTab(value: unknown): value is MetricDetailTab {
  return METRIC_DETAIL_TABS.some((tab) => tab.value === value);
}

export function visibleMetricDetailTabs(permissions: MetricDetailPermissions) {
  return METRIC_DETAIL_TABS.filter(
    (tab) => tab.value !== "custom_properties" || permissions.ViewCustomFields
  );
}

export function metricDisplayName(
  metric?: Pick<Metric, "displayName" | "fullyQualifiedName" | "name">
) {
  return (
    metric?.displayName?.trim() || metric?.name?.trim() || metric?.fullyQualifiedName?.trim() || "-"
  );
}

export function metricFqn(metric?: Pick<Metric, "fullyQualifiedName" | "name">) {
  return metric?.fullyQualifiedName || metric?.name || "";
}

export function metricDetailPath(metric?: Pick<Metric, "fullyQualifiedName" | "name">) {
  const fqn = metricFqn(metric);
  return fqn
    ? `/ontology/governance/metrics/${encodeURIComponent(fqn)}`
    : "/ontology/governance/metrics";
}

export function referenceDisplayName(reference?: EntityReference) {
  return (
    reference?.displayName?.trim() ||
    reference?.name?.trim() ||
    reference?.fullyQualifiedName?.trim() ||
    reference?.id?.trim() ||
    "-"
  );
}

export function tagLabel(tag?: TagLabel) {
  return tag?.displayName || tag?.name || tag?.tagFQN || "-";
}

export function stripHtml(value?: string) {
  return (
    value
      ?.replace(/<[^>]*>/g, " ")
      .replace(/\s+/g, " ")
      .trim() ?? ""
  );
}

export function getTierTag(tags?: TagLabel[]) {
  return (tags ?? []).find((tag) => tag.tagFQN?.startsWith("Tier."));
}

export function getCertificationTag(tags?: TagLabel[]) {
  return (tags ?? []).find((tag) => {
    const source = tag.source?.toLowerCase();
    const fqn = tag.tagFQN?.toLowerCase() ?? "";
    return source === "certification" || fqn.startsWith("certification.");
  });
}

export function getMetricCertificationTag(metric?: Metric) {
  const certification = metric?.certification;
  if (certification && typeof certification === "object") {
    if ("tagLabel" in certification) {
      return certification.tagLabel as TagLabel;
    }
    if ("tagFQN" in certification) {
      return certification as TagLabel;
    }
  }
  return getCertificationTag(metric?.tags);
}

export function getMetricClassificationTags(tags?: TagLabel[]) {
  return (tags ?? []).filter(
    (tag) =>
      tag.source === "Classification" &&
      !tag.tagFQN?.startsWith("Tier.") &&
      !tag.tagFQN?.toLowerCase().startsWith("certification.")
  );
}

export function getMetricGlossaryTerms(tags?: TagLabel[]) {
  return (tags ?? []).filter((tag) => tag.source === "Glossary");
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

export function buildMetricReplacePatch(
  source: Metric,
  path: keyof Pick<Metric, "extension" | "metricExpression">,
  value: unknown
): JsonPatchOperation[] {
  return [
    {
      op: source[path] === undefined ? "add" : "replace",
      path: `/${path}`,
      value,
    },
  ];
}
