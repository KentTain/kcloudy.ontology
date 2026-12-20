import { request } from "../metadata-client";
import type {
  AlertDestination,
  AlertDiagnosticInfo,
  AlertEventStatus,
  AlertEventsRecord,
  AlertEventsResponse,
  AlertFormValues,
  AlertListParams,
  AlertListResponse,
  AlertListResult,
  AlertPatchOperation,
  AlertProviderType,
  AlertResourceFunctionsResponse,
  AlertType,
  CreateEventSubscription,
  EventSubscription,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 10;
// 本项目后端订阅面为 eventSubscriptions 工厂 collection（OM vendor 的 /events/subscriptions 路径未实现，恒 404）
const SUBSCRIPTIONS_URL = `${API_PREFIX}/eventSubscriptions`;

function buildListQuery(params: AlertListParams): string {
  const page = params.page ?? 1;
  const size = params.size ?? params.limit ?? DEFAULT_PAGE_SIZE;
  const searchParams = new URLSearchParams();

  searchParams.set("limit", String(size));
  searchParams.set("offset", String((page - 1) * size));
  searchParams.set("include", params.include ?? "non-deleted");

  if (params.after) {
    searchParams.set("after", params.after);
  }
  if (params.before) {
    searchParams.set("before", params.before);
  }
  if (params.alertType) {
    searchParams.set("alertType", params.alertType);
  }
  if (params.status) {
    searchParams.set("status", params.status);
  }

  return searchParams.toString();
}

function valuesEqual(left: unknown, right: unknown) {
  return JSON.stringify(left ?? null) === JSON.stringify(right ?? null);
}

function buildPatchOperations(
  original: EventSubscription,
  updates: EventSubscription
): AlertPatchOperation[] {
  const fields: Array<keyof EventSubscription> = [
    "description",
    "displayName",
    "filteringRules",
    "input",
    "destinations",
    "owners",
  ];
  const operations: AlertPatchOperation[] = [];

  for (const field of fields) {
    const nextValue = updates[field];
    const currentValue = original[field];
    if (valuesEqual(currentValue, nextValue)) {
      continue;
    }

    operations.push({
      op: currentValue === undefined ? "add" : "replace",
      path: `/${String(field)}`,
      value: nextValue,
    });
  }

  return operations;
}

function encodeFqn(fqn: string) {
  return encodeURIComponent(fqn);
}

function normalizeDestination(destination: AlertDestination, defaults: AlertFormValues) {
  const { destinationType: _destinationType, config, ...rest } = destination;
  return {
    ...rest,
    config: normalizeDestinationConfig(config),
    readTimeout: defaults.readTimeout,
    timeout: defaults.timeout,
  };
}

function normalizeDestinationConfig(config: AlertDestination["config"]) {
  if (!config) {
    return undefined;
  }

  const { headers, queryParams, ...rest } = config;
  return {
    ...rest,
    headers: keyValueArrayToObject(headers),
    queryParams: keyValueArrayToObject(queryParams),
  };
}

function keyValueArrayToObject(
  value: AlertDestination["config"] extends { headers?: infer H } ? H : unknown
): Record<string, string> | undefined {
  if (!Array.isArray(value)) {
    return value as Record<string, string> | undefined;
  }

  return value.reduce<Record<string, string>>((record, item) => {
    if (item?.key) {
      record[item.key] = item.value ?? "";
    }
    return record;
  }, {});
}

export interface SaveAlertOptions {
  alertType?: AlertType;
  provider?: AlertProviderType;
}

export function createAlertPayload(
  values: AlertFormValues,
  options: SaveAlertOptions = {}
): CreateEventSubscription {
  const displayName = values.displayName.trim();
  const name =
    values.name?.trim() || `openMetadata_alert_${Math.random().toString(36).slice(2, 11)}`;

  return {
    alertType: options.alertType ?? values.alertType,
    description: values.description?.trim() || undefined,
    destinations: values.destinations.map((destination) =>
      normalizeDestination(destination, values)
    ),
    displayName,
    filteringRules: {
      resources: values.resources,
    },
    input: {
      actions: values.input.actions ?? [],
      filters: values.input.filters ?? [],
    },
    name,
    provider: options.provider ?? values.provider,
  };
}

export function updateAlertPayload(
  original: EventSubscription,
  values: AlertFormValues
): EventSubscription {
  return {
    ...original,
    description: values.description?.trim() || undefined,
    destinations: values.destinations.map((destination) =>
      normalizeDestination(destination, values)
    ),
    displayName: values.displayName.trim(),
    filteringRules: {
      ...original.filteringRules,
      resources: values.resources,
    },
    input: {
      actions: values.input.actions ?? [],
      filters: values.input.filters ?? [],
    },
  };
}

export const alerts = {
  createAlert: (payload: CreateEventSubscription) =>
    request<EventSubscription>(SUBSCRIPTIONS_URL, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  deleteAlert: (id: string) =>
    request<void>(`${SUBSCRIPTIONS_URL}/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),
  getAlertByFqn: (fqn: string) =>
    request<EventSubscription>(`${SUBSCRIPTIONS_URL}/name/${encodeFqn(fqn)}?include=all`),
  getAlertDiagnosticInfo: (fqn: string) =>
    request<AlertDiagnosticInfo>(`${SUBSCRIPTIONS_URL}/name/${encodeFqn(fqn)}/diagnosticInfo`),
  getAlertEvents: ({
    id,
    limit = DEFAULT_PAGE_SIZE,
    offset = 0,
    status,
    signal,
  }: {
    id: string;
    limit?: number;
    offset?: number;
    signal?: AbortSignal;
    status?: AlertEventStatus;
  }) => {
    const searchParams = new URLSearchParams();
    searchParams.set("limit", String(limit));
    searchParams.set("paginationOffset", String(offset));
    if (status) {
      searchParams.set("status", status);
    }

    return request<AlertEventsResponse>(
      `${SUBSCRIPTIONS_URL}/id/${encodeURIComponent(id)}/listEvents?${searchParams.toString()}`,
      { signal }
    );
  },
  getAlertEventsRecord: (fqn: string) =>
    request<AlertEventsRecord>(
      `${SUBSCRIPTIONS_URL}/name/${encodeFqn(fqn)}/eventsRecord?listCountOnly=true`
    ),
  getNotificationResourceFunctions: () =>
    request<AlertResourceFunctionsResponse>(`${SUBSCRIPTIONS_URL}/Notification/resources`),
  getObservabilityResourceFunctions: () =>
    request<AlertResourceFunctionsResponse>(`${SUBSCRIPTIONS_URL}/observability/resources`),
  getResourceFunctions: () => alerts.getObservabilityResourceFunctions(),
  listAlerts: async ({
    page = 1,
    signal,
    size = DEFAULT_PAGE_SIZE,
    ...params
  }: AlertListParams): Promise<AlertListResult> => {
    const response = await request<AlertListResponse>(
      `${SUBSCRIPTIONS_URL}?${buildListQuery({ ...params, page, size })}`,
      { signal }
    );

    return {
      items: response.data,
      page,
      size,
      total: response.paging.total,
    };
  },
  patchAlert: (id: string, patch: AlertPatchOperation[]) =>
    request<EventSubscription>(`${SUBSCRIPTIONS_URL}/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
  saveAlert: async (
    values: AlertFormValues,
    original?: EventSubscription,
    options: SaveAlertOptions = {}
  ) => {
    if (!original) {
      return alerts.createAlert(createAlertPayload(values, options));
    }

    const updated = updateAlertPayload(original, values);
    const patch = buildPatchOperations(original, updated);
    if (patch.length === 0) {
      return original;
    }
    return alerts.patchAlert(original.id, patch);
  },
  syncOffset: (fqn: string) =>
    request<void>(`${SUBSCRIPTIONS_URL}/name/${encodeFqn(fqn)}/syncOffset`, {
      method: "PUT",
    }),
  testDestination: (destinations: AlertDestination[]) =>
    request<AlertDestination[]>(`${SUBSCRIPTIONS_URL}/testDestination`, {
      body: JSON.stringify({ destinations }),
      method: "POST",
    }),
};
