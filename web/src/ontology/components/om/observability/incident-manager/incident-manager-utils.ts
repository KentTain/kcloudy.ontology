import type {
  IncidentOption,
  IncidentSeverity,
  TestCaseFailureReasonType,
  TestCaseResolutionStatus,
  TestCaseResolutionStatusType,
} from "@/ontology/api/om";
import type { EntityReference } from "@/ontology/api/om/schemas/explore";

export const incidentStatusOptions: Array<{
  label: string;
  value: TestCaseResolutionStatusType;
}> = [
  { label: "新建", value: "New" },
  { label: "已确认", value: "Ack" },
  { label: "已分派", value: "Assigned" },
  { label: "已解决", value: "Resolved" },
];

export const incidentSeverityOptions: Array<{
  label: string;
  value: IncidentSeverity;
}> = [
  { label: "Severity 1", value: "Severity1" },
  { label: "Severity 2", value: "Severity2" },
  { label: "Severity 3", value: "Severity3" },
  { label: "Severity 4", value: "Severity4" },
  { label: "Severity 5", value: "Severity5" },
];

export const failureReasonOptions: Array<{
  label: string;
  value: TestCaseFailureReasonType;
}> = [
  { label: "重复数据", value: "Duplicates" },
  { label: "误报", value: "FalsePositive" },
  { label: "缺失数据", value: "MissingData" },
  { label: "超出边界", value: "OutOfBounds" },
  { label: "其他", value: "Other" },
];

export const dateRangeOptions = [
  { label: "全部创建时间", value: "all" },
  { label: "昨天", value: "yesterday" },
  { label: "3 天内", value: "last_3_days" },
  { label: "7 天内", value: "last_7_days" },
  { label: "14 天内", value: "last_14_days" },
  { label: "60 天内", value: "last_60_days" },
] satisfies Array<{ label: string; value: DateRangeKey }>;

export type DateRangeKey =
  | "all"
  | "yesterday"
  | "last_3_days"
  | "last_7_days"
  | "last_14_days"
  | "last_60_days";

export const statusTransitions: Record<
  TestCaseResolutionStatusType,
  TestCaseResolutionStatusType[]
> = {
  Ack: ["Assigned", "Resolved"],
  Assigned: ["Resolved"],
  New: ["Ack", "Assigned", "Resolved"],
  Resolved: [],
};

export function getEntityName(entity?: EntityReference) {
  return entity?.displayName || entity?.name || entity?.fullyQualifiedName || (entity ? "--" : "");
}

export function getIncidentStatusLabel(status?: string) {
  return incidentStatusOptions.find((option) => option.value === status)?.label || status || "--";
}

export function getSeverityLabel(severity?: string) {
  return (
    incidentSeverityOptions.find((option) => option.value === severity)?.label ||
    severity ||
    "无严重程度"
  );
}

export function getFailureReasonLabel(reason?: string) {
  return failureReasonOptions.find((option) => option.value === reason)?.label || reason || "--";
}

export function formatIncidentTime(timestamp?: number) {
  if (!timestamp) {
    return "--";
  }

  return new Intl.DateTimeFormat("zh-CN", {
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(new Date(timestamp));
}

export function getTableFqn(testCaseFqn?: string) {
  if (!testCaseFqn) {
    return "";
  }

  const markerIndex = testCaseFqn.lastIndexOf(".testSuite.");
  if (markerIndex > -1) {
    return testCaseFqn.slice(0, markerIndex);
  }

  const parts = testCaseFqn.split(".");
  return parts.length > 1 ? parts.slice(0, -1).join(".") : testCaseFqn;
}

export function getTableName(testCaseFqn?: string) {
  const tableFqn = getTableFqn(testCaseFqn);
  const parts = tableFqn.split(".");
  return parts.at(-1) || tableFqn || "--";
}

export function incidentRowKey(incident: TestCaseResolutionStatus) {
  return (
    incident.id ||
    incident.stateId ||
    incident.testCaseReference?.fullyQualifiedName ||
    `${incident.testCaseResolutionStatusType}-${incident.timestamp ?? ""}`
  );
}

export function createTestCaseOption(fullyQualifiedName: string, label?: string): IncidentOption {
  return {
    label: label || fullyQualifiedName,
    value: fullyQualifiedName,
  };
}

export function getDateRangeTimestamps(key: DateRangeKey) {
  const now = new Date();
  const end = now.getTime();

  if (key === "all") {
    return {};
  }

  if (key === "yesterday") {
    const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    const startOfYesterday = startOfToday - 24 * 60 * 60 * 1000;

    return {
      endTs: startOfToday - 1,
      startTs: startOfYesterday,
    };
  }

  const daysByKey: Record<Exclude<DateRangeKey, "all" | "yesterday">, number> = {
    last_3_days: 3,
    last_7_days: 7,
    last_14_days: 14,
    last_60_days: 60,
  };
  const days = daysByKey[key];

  return {
    endTs: end,
    startTs: end - days * 24 * 60 * 60 * 1000,
  };
}

export function canTransitionTo(
  current: TestCaseResolutionStatusType,
  next: TestCaseResolutionStatusType
) {
  return current === next || statusTransitions[current].includes(next);
}
