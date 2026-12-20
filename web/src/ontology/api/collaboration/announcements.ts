/**
 * 公告域 API（C10 余项 B1 尾巴）：实体公告 list / create / delete
 *
 * 取数形态：列表 body `{data, paging}` → 读 `.data ?? []`；单对象/删除 → 裸体。
 * startTime/endTime 为 OM epoch 毫秒整数（DateInput 的 yyyy-mm-dd 由弹窗转换）。
 */

import { apiClient } from "@/framework/api/client";

/** 公告（AnnouncementResource camelCase 契约；status 后端读时派生） */
export interface Announcement {
  id: string;
  name: string;
  displayName?: string | null;
  description?: string | null;
  entityLink: string;
  entityType: string;
  entityId: string;
  /** epoch 毫秒 */
  startTime: number;
  endTime: number;
  status: "Active" | "Expired";
  createdBy: string;
  createdAt?: string | null;
}

export interface AnnouncementListParams {
  entityLink?: string;
  /** true 仅返回时间窗内的公告（详情页横幅） */
  active?: boolean;
  limit?: number;
  offset?: number;
}

export interface AnnouncementCreateInput {
  name: string;
  displayName?: string;
  description?: string;
  entityLink: string;
  /** epoch 毫秒 */
  startTime: number;
  endTime: number;
}

export async function listAnnouncements(params?: AnnouncementListParams): Promise<Announcement[]> {
  const response = await apiClient.get<{ data: Announcement[] }, { data: Announcement[] }>(
    "/ontology/api/v1/announcements",
    {
      params,
    }
  );
  return response?.data ?? [];
}

export function createAnnouncement(input: AnnouncementCreateInput): Promise<Announcement> {
  return apiClient.post<Announcement, Announcement>("/ontology/api/v1/announcements", input);
}

export function deleteAnnouncement(id: string): Promise<void> {
  return apiClient.delete<void, void>(`/ontology/api/v1/announcements/${id}`);
}
