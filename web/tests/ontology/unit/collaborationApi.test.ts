/**
 * 协作域 API 契约测试（C10-B1 5.7）：tasks.ts + feed.ts 取数三形态。
 *
 * mock 返回「拦截器解包后的 body」：
 * - 任务列表 body = {data, paging} → 读 .data ?? []；listTasksPage 整页形态
 * - count 信封 body = {"data": {状态桶}} → 读 .data
 * - 单对象 / feed count（裸 int）/ 评论列表（裸 list）→ 裸体直用（含数组守卫）
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/framework/api/client", () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
}));

import { apiClient } from "@/framework/api/client";
import {
  addThreadPost,
  countThreads,
  createThread,
  deleteThreadPost,
  listThreadPosts,
  listThreads,
} from "@/ontology/api/collaboration/feed";
import {
  addTaskComment,
  buildEntityLink,
  closeTask,
  countTasks,
  createTask,
  deleteTaskComment,
  listTaskComments,
  listTasks,
  listTasksPage,
  resolveTask,
} from "@/ontology/api/collaboration/tasks";

const getMock = vi.mocked(apiClient.get);
const postMock = vi.mocked(apiClient.post);

describe("tasks API 取数契约", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("listTasks 读 {data, paging} body 的 .data ?? []", async () => {
    getMock.mockResolvedValueOnce({
      data: [{ id: "task-1", name: "Generic-x" }],
      paging: { total: 1 },
    });
    const rows = await listTasks({ status: "Open", assignee: "u1" });
    expect(rows).toHaveLength(1);
    expect(getMock).toHaveBeenCalledWith("/ontology/api/v1/tasks", {
      params: { status: "Open", assignee: "u1" },
    });
  });

  it("listTasks body 缺 data 时兜底空数组", async () => {
    getMock.mockResolvedValueOnce(undefined);
    expect(await listTasks()).toEqual([]);
  });

  it("listTasksPage 整页形态返回 data + paging（含兜底）", async () => {
    getMock.mockResolvedValueOnce({ data: [{ id: "t1" }], paging: { total: 9 } });
    const page = await listTasksPage({ limit: 10, offset: 0 });
    expect(page.data).toHaveLength(1);
    expect(page.paging.total).toBe(9);
    getMock.mockResolvedValueOnce(undefined);
    const fallback = await listTasksPage();
    expect(fallback.data).toEqual([]);
    expect(fallback.paging.total).toBe(0);
  });

  it("countTasks 读信封 .data（五桶）", async () => {
    getMock.mockResolvedValueOnce({
      data: { Open: 2, Approved: 1, Rejected: 0, Completed: 3, Cancelled: 0 },
    });
    const buckets = await countTasks({ assignee: "u1" });
    expect(buckets.Open).toBe(2);
    expect(buckets.Completed).toBe(3);
    expect(getMock).toHaveBeenCalledWith("/ontology/api/v1/tasks/count", {
      params: { assignee: "u1" },
    });
  });

  it("createTask 裸体直用（POST body camelCase）", async () => {
    postMock.mockResolvedValueOnce({ id: "task-9", status: "Open" });
    const task = await createTask({
      type: "DescriptionUpdate",
      about: buildEntityLink("table", "svc.db.schema.orders"),
      payload: { newValue: "新描述" },
    });
    expect(task.id).toBe("task-9");
    expect(postMock).toHaveBeenCalledWith("/ontology/api/v1/tasks", {
      type: "DescriptionUpdate",
      about: "<#E::table::svc.db.schema.orders>",
      payload: { newValue: "新描述" },
    });
  });

  it("buildEntityLink 生成 OM entityLink 形态", () => {
    expect(buildEntityLink("glossaryTerm", "crm.customer")).toBe(
      "<#E::glossaryTerm::crm.customer>"
    );
  });

  it("resolveTask / closeTask 裸体直用（POST 流转端点）", async () => {
    postMock.mockResolvedValue({ id: "task-1", status: "Approved" });
    const resolved = await resolveTask("task-1", {
      resolutionType: "Approved",
      comment: "同意",
      newValue: "改后描述",
    });
    expect(resolved.status).toBe("Approved");
    expect(postMock).toHaveBeenCalledWith("/ontology/api/v1/tasks/task-1/resolve", {
      resolutionType: "Approved",
      comment: "同意",
      newValue: "改后描述",
    });
    await closeTask("task-1", "Cancelled", "不需要了");
    expect(postMock).toHaveBeenCalledWith("/ontology/api/v1/tasks/task-1/close", {
      status: "Cancelled",
      comment: "不需要了",
    });
  });

  it("评论：列表裸 list 数组守卫 + 新增 body {message}", async () => {
    getMock.mockResolvedValueOnce(undefined);
    expect(await listTaskComments("task-1")).toEqual([]);
    getMock.mockResolvedValueOnce([{ id: "c1", message: "看下" }]);
    const comments = await listTaskComments("task-1");
    expect(comments).toHaveLength(1);
    postMock.mockResolvedValueOnce({ id: "c2", message: "同意" });
    await addTaskComment("task-1", "同意");
    expect(postMock).toHaveBeenCalledWith("/ontology/api/v1/tasks/task-1/comments", {
      message: "同意",
    });
    await deleteTaskComment("c1");
    expect(vi.mocked(apiClient.delete)).toHaveBeenCalledWith("/ontology/api/v1/tasks/comments/c1");
  });
});

describe("feed API 取数契约", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("listThreads 读 {data, paging} body 的 .data ?? []（about 过滤）", async () => {
    getMock.mockResolvedValueOnce({
      data: [{ id: "th1", postsCount: 2 }],
      paging: { total: 1 },
    });
    const threads = await listThreads({ about: "<#E::table::t>", limit: 10 });
    expect(threads[0].postsCount).toBe(2);
    expect(getMock).toHaveBeenCalledWith("/ontology/api/v1/feed", {
      params: { about: "<#E::table::t>", limit: 10 },
    });
    getMock.mockResolvedValueOnce(undefined);
    expect(await listThreads()).toEqual([]);
  });

  it("countThreads 裸体 int 直用", async () => {
    getMock.mockResolvedValueOnce(5);
    expect(await countThreads("<#E::table::t>")).toBe(5);
    expect(getMock).toHaveBeenCalledWith("/ontology/api/v1/feed/count", {
      params: { about: "<#E::table::t>" },
    });
  });

  it("createThread 裸体直用（POST body）", async () => {
    postMock.mockResolvedValueOnce({ id: "th1", message: "首帖" });
    const thread = await createThread({ about: "<#E::table::t>", message: "首帖" });
    expect(thread.id).toBe("th1");
    expect(postMock).toHaveBeenCalledWith("/ontology/api/v1/feed", {
      about: "<#E::table::t>",
      message: "首帖",
    });
  });

  it("帖子：列表数组守卫 + 回帖 + 删帖", async () => {
    getMock.mockResolvedValueOnce(undefined);
    expect(await listThreadPosts("th1")).toEqual([]);
    getMock.mockResolvedValueOnce([{ id: "p1", message: "回帖" }]);
    expect(await listThreadPosts("th1")).toHaveLength(1);
    postMock.mockResolvedValueOnce({ id: "p2", message: "再回" });
    await addThreadPost("th1", "再回");
    expect(postMock).toHaveBeenCalledWith("/ontology/api/v1/feed/th1/posts", {
      message: "再回",
    });
    await deleteThreadPost("p2");
    expect(vi.mocked(apiClient.delete)).toHaveBeenCalledWith("/ontology/api/v1/feed/posts/p2");
  });
});
