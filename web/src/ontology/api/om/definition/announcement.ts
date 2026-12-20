import { request } from "../metadata-client";
import type {
  AnnouncementListParams,
  AnnouncementListResponse,
  CreateAnnouncementThread,
  FeedThread,
  JsonPatchOperation,
} from "../schemas";

const API_PREFIX = "/api/v1";
const FEED_URL = `${API_PREFIX}/feed`;
const JSON_PATCH_HEADERS = {
  "Content-Type": "application/json-patch+json",
};

function buildQuery(params: Record<string, unknown>) {
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (
      value === undefined ||
      value === null ||
      value === "" ||
      (Array.isArray(value) && value.length === 0)
    ) {
      continue;
    }
    searchParams.set(key, Array.isArray(value) ? value.join(",") : String(value));
  }
  return searchParams.toString();
}

function valuesEqual(left: unknown, right: unknown) {
  return JSON.stringify(left ?? null) === JSON.stringify(right ?? null);
}

function escapeJsonPointer(value: string) {
  return value.replace(/~/g, "~0").replace(/\//g, "~1");
}

function buildPatchOperations<T extends Record<string, unknown>>(
  original: T,
  updates: Partial<T>,
  fields: string[]
): JsonPatchOperation[] {
  const operations: JsonPatchOperation[] = [];

  for (const field of fields) {
    if (!(field in updates)) {
      continue;
    }

    const nextValue = updates[field];
    const currentValue = original[field];
    const path = `/${escapeJsonPointer(field)}`;

    if (nextValue === undefined || nextValue === null) {
      if (currentValue !== undefined && currentValue !== null) {
        operations.push({ op: "remove", path });
      }
      continue;
    }

    if (valuesEqual(currentValue, nextValue)) {
      continue;
    }

    operations.push({
      op: currentValue === undefined ? "add" : "replace",
      path,
      value: nextValue,
    });
  }

  return operations;
}

export const announcement = {
  create: (payload: CreateAnnouncementThread) =>
    request<FeedThread>(FEED_URL, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  delete: (threadId: string) =>
    request<FeedThread | undefined>(`${FEED_URL}/${encodeURIComponent(threadId)}`, {
      method: "DELETE",
    }),
  list: (params: AnnouncementListParams): Promise<AnnouncementListResponse> =>
    request<AnnouncementListResponse>(
      `${FEED_URL}?${buildQuery({
        after: params.after,
        entityLink: params.entityLink,
        limit: params.limit ?? 50,
        type: params.type ?? "Announcement",
      })}`,
      { signal: params.signal }
    ),
  patch: (threadId: string, patch: JsonPatchOperation[]) =>
    request<FeedThread>(`${FEED_URL}/${encodeURIComponent(threadId)}`, {
      body: JSON.stringify(patch),
      headers: JSON_PATCH_HEADERS,
      method: "PATCH",
    }),
  update: (
    original: FeedThread,
    updates: Pick<FeedThread, "announcement" | "message">
  ): Promise<FeedThread> => {
    const patch = buildPatchOperations(
      original as unknown as Record<string, unknown>,
      updates as Record<string, unknown>,
      ["message", "announcement"]
    );
    if (patch.length === 0) {
      return Promise.resolve(original);
    }

    return announcement.patch(original.id, patch);
  },
};
