import { request } from "../metadata-client";
import type { CreateQueryPayload, JsonPatchOperation, QueryEntity } from "../schemas";

const API_PREFIX = "/api/v1";

export const query = {
  create: (payload: CreateQueryPayload) =>
    request<QueryEntity>(`${API_PREFIX}/queries`, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  delete: (id: string) =>
    request<void>(`${API_PREFIX}/queries/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),
  patch: (id: string, payload: JsonPatchOperation[]) =>
    request<QueryEntity>(`${API_PREFIX}/queries/${encodeURIComponent(id)}`, {
      body: JSON.stringify(payload),
      headers: {
        "Content-Type": "application/json-patch+json",
      },
      method: "PATCH",
    }),
};
