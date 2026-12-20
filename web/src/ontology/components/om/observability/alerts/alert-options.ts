import type {
  AlertDestination,
  AlertEffect,
  AlertFilterRule,
  AlertFormValues,
  AlertProviderType,
  AlertType,
  EventSubscription,
  KeyValuePair,
  SubscriptionCategory,
  SubscriptionType,
} from "@/ontology/api/om";

export interface AlertOption<T extends string = string> {
  label: string;
  value: T;
}

export const defaultReadTimeout = 12;
export const defaultConnectionTimeout = 10;

export const internalDestinationOptions: AlertOption<SubscriptionCategory>[] = [
  { label: "管理员", value: "Admins" },
  { label: "任务负责人", value: "Assignees" },
  { label: "关注者", value: "Followers" },
  { label: "提及用户", value: "Mentions" },
  { label: "所有者", value: "Owners" },
  { label: "团队", value: "Teams" },
  { label: "用户", value: "Users" },
];

export const externalDestinationOptions: AlertOption<SubscriptionType>[] = [
  { label: "Email", value: "Email" },
  { label: "Slack", value: "Slack" },
  { label: "MS Teams", value: "MsTeams" },
  { label: "Google Chat", value: "GChat" },
  { label: "Webhook", value: "Webhook" },
];

export const subscriptionTypeOptions: AlertOption<SubscriptionType>[] = [
  { label: "Email", value: "Email" },
  { label: "Slack", value: "Slack" },
  { label: "MS Teams", value: "MsTeams" },
  { label: "Google Chat", value: "GChat" },
  { label: "Webhook", value: "Webhook" },
];

export const authTypeOptions: AlertOption[] = [
  { label: "无认证", value: "none" },
  { label: "Bearer HMAC Signature", value: "bearer" },
  { label: "OAuth2 Client Credentials", value: "oauth2" },
];

export const httpMethodOptions: AlertOption[] = [
  { label: "POST", value: "POST" },
  { label: "PUT", value: "PUT" },
];

export const recentEventFilterOptions = [
  { label: "全部事件", value: "all" },
  { label: "成功", value: "successful" },
  { label: "待处理", value: "pending" },
  { label: "失败", value: "failed" },
] as const;

export type RecentEventFilter = (typeof recentEventFilterOptions)[number]["value"];

export function alertDisplayName(alert?: Partial<EventSubscription>) {
  return alert?.displayName || alert?.name || "--";
}

export function normalizeProvider(provider?: string): AlertProviderType {
  const normalized = provider?.toLowerCase();
  if (normalized === "system" || normalized === "automation") {
    return normalized;
  }
  return "user";
}

export function isSystemProvider(provider?: string) {
  return normalizeProvider(provider) === "system";
}

export function providerLabel(provider?: string) {
  const normalized = normalizeProvider(provider);
  if (normalized === "system") {
    return "系统";
  }
  if (normalized === "automation") {
    return "自动化";
  }
  return "用户";
}

export function ruleDisplayName(rule?: Partial<AlertFilterRule>) {
  return rule?.displayName || rule?.name || "--";
}

export function effectLabel(effect?: AlertEffect) {
  return effect === "exclude" ? "排除" : "包含";
}

export function destinationTypeLabel(value?: string) {
  return (
    internalDestinationOptions.find((option) => option.value === value)?.label ||
    externalDestinationOptions.find((option) => option.value === value)?.label ||
    subscriptionTypeOptions.find((option) => option.value === value)?.label ||
    value ||
    "--"
  );
}

export function isInternalDestination(value?: string) {
  return internalDestinationOptions.some((option) => option.value === value);
}

export function endpointPlaceholder(type?: string) {
  switch (type) {
    case "Slack":
      return "https://hooks.slack.com/services/XXXXX/XXXXX/XXXXX";
    case "MsTeams":
      return "https://outlook.office.com/webhook/XXXXX/XXXXX/XXXXX";
    case "GChat":
      return "https://chat.googleapis.com/v1/spaces/XXXXX/messages?key=XXXXX";
    case "Webhook":
      return "https://example.com";
    case "Email":
      return "ops@example.com, data@example.com";
    default:
      return "请输入配置";
  }
}

export function optionFromValue<T extends string>(value: T | undefined, options: AlertOption<T>[]) {
  return options.find((option) => option.value === value) ?? null;
}

export function optionsFromValues<T extends string>(
  values: T[] | undefined,
  options: AlertOption<T>[]
) {
  return options.filter((option) => values?.includes(option.value));
}

export function singleOptionValue<T extends string>(option: AlertOption<T> | null) {
  return option?.value;
}

export function multipleOptionValues<T extends string>(options: AlertOption<T>[] | null) {
  return options?.map((option) => option.value) ?? [];
}

export function keyValueObjectToArray(
  value?: Record<string, string> | KeyValuePair[]
): KeyValuePair[] {
  if (!value) {
    return [];
  }
  if (Array.isArray(value)) {
    return value.map((item) => ({
      key: item.key ?? "",
      value: item.value ?? "",
    }));
  }

  return Object.entries(value).map(([key, itemValue]) => ({
    key,
    value: String(itemValue ?? ""),
  }));
}

export function receiversToString(receivers?: string[]) {
  return receivers?.join(", ") ?? "";
}

export function stringToReceivers(value?: string) {
  return (value ?? "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function formValuesFromAlert(
  alert?: EventSubscription,
  defaults: {
    alertType?: AlertType;
    provider?: AlertProviderType;
  } = {}
): AlertFormValues {
  const firstDestination = alert?.destinations?.[0];
  return {
    alertType: alert?.alertType ?? defaults.alertType ?? "Observability",
    description: alert?.description ?? "",
    destinations: (alert?.destinations ?? []).map(formDestinationFromAlert),
    displayName: alertDisplayName(alert) === "--" ? "" : alertDisplayName(alert),
    input: {
      actions: alert?.input?.actions ?? [],
      filters: alert?.input?.filters ?? [],
    },
    name: alert?.name,
    provider: alert?.provider ? normalizeProvider(alert.provider) : (defaults.provider ?? "user"),
    readTimeout: firstDestination?.readTimeout ?? defaultReadTimeout,
    resources: alert?.filteringRules?.resources ?? [],
    timeout: firstDestination?.timeout ?? defaultConnectionTimeout,
  };
}

function formDestinationFromAlert(destination: AlertDestination): AlertDestination {
  const destinationType =
    destination.category === "External" ? destination.type : destination.category;
  return {
    ...destination,
    config: {
      ...destination.config,
      headers: keyValueObjectToArray(destination.config?.headers as Record<string, string>),
      queryParams: keyValueObjectToArray(destination.config?.queryParams as Record<string, string>),
    },
    destinationType,
  };
}

export function defaultFormValues(defaults?: {
  alertType?: AlertType;
  provider?: AlertProviderType;
}): AlertFormValues {
  return formValuesFromAlert(undefined, defaults);
}
