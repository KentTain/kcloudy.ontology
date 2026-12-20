/**
 * 会话线程 API（C10-B1）：实体会话线程与帖子（FeedResource 契约）
 *
 * 取数三形态：线程列表 body `{data, paging}` → 读 `.data ?? []`；
 * count 裸体 int → 直接用；线程/帖子单对象 → 裸体直用。
 */

import { apiClient } from "@/framework/api/client";

/** OM reaction 条目（C10 余项 B1 尾巴）：{reactionType, user, reactedAt} */
export interface ReactionEntry {
  reactionType: string;
  user: { id: string; name?: string | null };
  reactedAt?: string | null;
}

export interface FeedThread {
  id: string;
  type: string;
  about: string;
  entityType: string;
  entityId: string;
  message: string;
  postsCount: number;
  resolved: boolean;
  reactions?: ReactionEntry[];
  createdBy: string;
  createdAt?: string | null;
  updatedAt?: string | null;
}

export interface FeedPost {
  id: string;
  threadId: string;
  message: string;
  reactions: ReactionEntry[];
  createdBy: string;
  createdAt?: string | null;
}

export function createThread(body: {
  about: string;
  message: string;
  type?: string;
}): Promise<FeedThread> {
  return apiClient.post<FeedThread, FeedThread>("/ontology/api/v1/feed", body);
}

export async function listThreads(params?: {
  about?: string;
  limit?: number;
  offset?: number;
}): Promise<FeedThread[]> {
  const response = await apiClient.get<{ data: FeedThread[] }, { data: FeedThread[] }>(
    "/ontology/api/v1/feed",
    {
      params,
    }
  );
  return response?.data ?? [];
}

/** 线程计数（裸体 int） */
export function countThreads(about?: string): Promise<number> {
  return apiClient.get<number, number>("/ontology/api/v1/feed/count", { params: { about } });
}

export function getThread(threadId: string): Promise<FeedThread> {
  return apiClient.get<FeedThread, FeedThread>(`/ontology/api/v1/feed/${threadId}`);
}

/** 删线程（仅创建人；帖子级联清理） */
export function deleteThread(threadId: string): Promise<void> {
  return apiClient.delete<void, void>(`/ontology/api/v1/feed/${threadId}`);
}

// ========== 帖子（postsCount 同事务维护） ==========

export async function listThreadPosts(threadId: string): Promise<FeedPost[]> {
  const response = await apiClient.get<FeedPost[], FeedPost[]>(
    `/ontology/api/v1/feed/${threadId}/posts`
  );
  return Array.isArray(response) ? response : [];
}

export function addThreadPost(threadId: string, message: string): Promise<FeedPost> {
  return apiClient.post<FeedPost, FeedPost>(`/ontology/api/v1/feed/${threadId}/posts`, { message });
}

export function updateThreadPost(postId: string, message: string): Promise<FeedPost> {
  return apiClient.put<FeedPost, FeedPost>(`/ontology/api/v1/feed/posts/${postId}`, { message });
}

export function deleteThreadPost(postId: string): Promise<void> {
  return apiClient.delete<void, void>(`/ontology/api/v1/feed/posts/${postId}`);
}

// ========== reactions 切换（C10 余项 B1 尾巴：8 型枚举 toggle） ==========

export function toggleThreadReaction(threadId: string, reactionType: string): Promise<FeedThread> {
  return apiClient.put<FeedThread, FeedThread>(
    `/ontology/api/v1/feed/threads/${threadId}/reactions`,
    {
      reactionType,
    }
  );
}

export function togglePostReaction(
  threadId: string,
  postId: string,
  reactionType: string
): Promise<FeedPost> {
  return apiClient.put<FeedPost, FeedPost>(
    `/ontology/api/v1/feed/threads/${threadId}/posts/${postId}/reactions`,
    { reactionType }
  );
}
