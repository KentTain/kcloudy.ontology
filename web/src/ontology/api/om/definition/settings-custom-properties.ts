import { request } from "../metadata-client";
import type {
  CustomProperty,
  CustomPropertyPayload,
  MetadataType,
  MetadataTypeListResponse,
  MetadataTypePatch,
} from "../schemas";

const API_PREFIX = "/api/v1";

function queryString(params: Record<string, string | number | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === "") {
      continue;
    }
    search.set(key, String(value));
  }

  const serialized = search.toString();
  return serialized ? `?${serialized}` : "";
}

function patchInit(body: MetadataTypePatch, signal?: AbortSignal): RequestInit {
  return {
    body: JSON.stringify(body),
    headers: {
      "Content-Type": "application/json-patch+json",
    },
    method: "PATCH",
    signal,
  };
}

export const settingsCustomProperties = {
  addPropertyToEntity: (
    typeId: string,
    body: CustomPropertyPayload,
    options: { signal?: AbortSignal } = {}
  ) =>
    request<CustomProperty>(`${API_PREFIX}/metadata/types/${encodeURIComponent(typeId)}`, {
      body: JSON.stringify(body),
      method: "PUT",
      signal: options.signal,
    }),
  getAllCustomProperties: (options: { signal?: AbortSignal } = {}) =>
    request<Record<string, CustomProperty[]>>(`${API_PREFIX}/metadata/types/customProperties`, {
      signal: options.signal,
    }),
  getCustomPropertiesByEntityType: (entityType: string, options: { signal?: AbortSignal } = {}) =>
    request<CustomProperty[]>(
      `${API_PREFIX}/metadata/types/name/${encodeURIComponent(entityType)}/customProperties`,
      { signal: options.signal }
    ),
  getTypeByFqn: (typeFqn: string, options: { signal?: AbortSignal } = {}) =>
    request<MetadataType>(
      `${API_PREFIX}/metadata/types/name/${encodeURIComponent(typeFqn)}${queryString({ fields: "customProperties" })}`,
      {
        signal: options.signal,
      }
    ),
  getTypeListByCategory: (
    category: "field" | "entity",
    limit = 20,
    options: { signal?: AbortSignal } = {}
  ) =>
    request<MetadataTypeListResponse>(
      `${API_PREFIX}/metadata/types${queryString({ category, limit })}`,
      { signal: options.signal }
    ),
  updateType: (typeId: string, body: MetadataTypePatch, options: { signal?: AbortSignal } = {}) =>
    request<MetadataType>(
      `${API_PREFIX}/metadata/types/${encodeURIComponent(typeId)}`,
      patchInit(body, options.signal)
    ),
};
