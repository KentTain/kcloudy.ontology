import { request } from "../metadata-client";
import type { EntityActivityParams, FeedCountResponse, FeedListResponse } from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 20;

function buildQuery(params: Record<string, unknown>) {
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    searchParams.set(key, String(value));
  }

  return searchParams.toString();
}

function activityEntityLink(params: EntityActivityParams) {
  return `<#E::${params.entityType}::${params.entityFqn}>`;
}

export const feed = {
  getActivityCount: (params: EntityActivityParams) =>
    request<FeedCountResponse>(
      `${API_PREFIX}/feed/count?${buildQuery({
        entityLink: activityEntityLink(params),
        taskStatus: params.taskStatus,
        type: params.type,
      })}`,
      { signal: params.signal }
    ),
  listActivities: (params: EntityActivityParams) =>
    request<FeedListResponse>(
      `${API_PREFIX}/feed?${buildQuery({
        after: params.after,
        entityLink: activityEntityLink(params),
        limit: params.limit ?? DEFAULT_PAGE_SIZE,
        taskStatus: params.taskStatus,
        type: params.type,
      })}`,
      { signal: params.signal }
    ),
};
