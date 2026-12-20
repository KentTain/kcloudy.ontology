/**
 * 实体社交 API（OM 兼容契约：followers/vote，C9）
 *
 * 后端为工厂 social capability：GET/PUT/DELETE /{collection}/{id}/followers、
 * PUT /{collection}/{id}/vote；票数冗余聚合随实体 payload.votes 返回。
 */

import { apiClient } from "@/framework/api/client";

/** OM List<UserId> 条目 */
export interface FollowerRef {
  id: string;
  type: string;
}

/** 关注列表（裸 list body，OM List<UserId> 形态） */
export async function listFollowers(collection: string, entityId: string): Promise<FollowerRef[]> {
  const response = await apiClient.get<FollowerRef[], FollowerRef[]>(
    `/ontology/api/v1/${collection}/${entityId}/followers`
  );
  return Array.isArray(response) ? response : [];
}

/** 关注（幂等；不 bump 实体版本） */
export function addFollower(collection: string, entityId: string, userId: string) {
  return apiClient.put(`/ontology/api/v1/${collection}/${entityId}/followers`, { userId });
}

/** 取消关注 */
export function removeFollower(collection: string, entityId: string, userId: string) {
  return apiClient.delete(`/ontology/api/v1/${collection}/${entityId}/followers/${userId}`);
}

/** 投票（up / down / unVoted；返回更新后实体，票数在 payload.votes） */
export function voteEntity(
  collection: string,
  entityId: string,
  upDown: "up" | "down" | "unVoted"
) {
  return apiClient.put(`/ontology/api/v1/${collection}/${entityId}/vote`, { upDown });
}
