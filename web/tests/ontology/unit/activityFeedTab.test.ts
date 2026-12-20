/**
 * 实体动态 tab 单元测试（二期 6.1 + C10-B1 5.5 双区升级）：
 * 下区事件轮询 + after 游标分页收敛；上区会话评论区（建线程/展开回帖/删帖，
 * GET /feed 按 about entityLink 过滤）。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/shared/entityDataPlane", () => ({
  listChangeEvents: vi.fn(),
}));

vi.mock("@/ontology/api/collaboration/feed", () => ({
  createThread: vi.fn(),
  listThreads: vi.fn(),
  countThreads: vi.fn(),
  deleteThread: vi.fn(),
  listThreadPosts: vi.fn(),
  addThreadPost: vi.fn(),
  deleteThreadPost: vi.fn(),
  toggleThreadReaction: vi.fn(),
  togglePostReaction: vi.fn(),
}));

import { useUserStore } from "@/framework/stores";
import {
  addThreadPost,
  createThread,
  deleteThread,
  deleteThreadPost,
  listThreadPosts,
  listThreads,
} from "@/ontology/api/collaboration/feed";
import { listChangeEvents } from "@/ontology/api/shared/entityDataPlane";
import EntityActivityFeedTab from "@/ontology/components/detail/EntityActivityFeedTab.vue";

const ENTITY = { id: "e1", fullyQualifiedName: "svc.db.schema.tbl" } as never;

function batch(from: number, to: number) {
  const events = [];
  for (let index = from; index <= to; index += 1) {
    events.push({
      id: `id-${index}`,
      eventType: "entityUpdated",
      entityType: "table",
      entityId: "e1",
    });
  }
  return events;
}

function _mount() {
  return mount(EntityActivityFeedTab, {
    props: { collection: "tables", entityType: "table", entity: ENTITY },
    attachTo: document.body,
  });
}

describe("EntityActivityFeedTab 动态 tab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setActivePinia(createPinia());
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: [],
    });
    document.body.innerHTML = "";
    vi.mocked(listThreads).mockResolvedValue([]);
    vi.mocked(listChangeEvents).mockResolvedValue([]);
  });

  it("首轮加载 30 条并出现加载更多", async () => {
    vi.mocked(listChangeEvents).mockResolvedValueOnce(batch(1, 30));
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();
    expect(listChangeEvents).toHaveBeenCalledWith({
      limit: 30,
      after: undefined,
      entityType: "table",
    });
    const items = document.body.querySelectorAll('[data-testid="activity-feed-list"] li');
    expect(items.length).toBe(30);
    expect(document.body.querySelector('[data-testid="load-more-events"]')).toBeTruthy();
    wrapper.unmount();
  });

  it("加载更多追加数据，尾批不足时收敛", async () => {
    vi.mocked(listChangeEvents)
      .mockResolvedValueOnce(batch(1, 30))
      .mockResolvedValueOnce(batch(31, 35));
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();
    const button = document.body.querySelector(
      '[data-testid="load-more-events"]'
    ) as HTMLElement | null;
    expect(button).toBeTruthy();
    button!.click();
    await flushPromises();
    await flushPromises();
    expect(listChangeEvents).toHaveBeenLastCalledWith({
      limit: 30,
      after: "id-30",
      entityType: "table",
    });
    const items = document.body.querySelectorAll('[data-testid="activity-feed-list"] li');
    expect(items.length).toBe(35);
    // 尾批（5 < 30）不足一页：加载更多收敛
    expect(document.body.querySelector('[data-testid="load-more-events"]')).toBeNull();
    wrapper.unmount();
  });

  it("空事件渲染空态（两区独立）", async () => {
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();
    expect(document.body.querySelector('[data-testid="activity-feed-empty"]')).toBeTruthy();
    expect(document.body.querySelector('[data-testid="threads-empty"]')).toBeTruthy();
    wrapper.unmount();
  });
});

describe("EntityActivityFeedTab 会话评论区（C10-B1）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setActivePinia(createPinia());
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: [],
    });
    document.body.innerHTML = "";
    vi.mocked(listChangeEvents).mockResolvedValue([]);
  });

  it("加载线程按 about entityLink 过滤并渲染线程卡片", async () => {
    vi.mocked(listThreads).mockResolvedValueOnce([
      {
        id: "th1",
        type: "Conversation",
        about: "<#E::table::svc.db.schema.tbl>",
        entityType: "table",
        entityId: "e1",
        message: "这张表谁负责？",
        postsCount: 2,
        resolved: false,
        createdBy: "u2",
      },
    ]);
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();

    expect(listThreads).toHaveBeenCalledWith({
      about: "<#E::table::svc.db.schema.tbl>",
      limit: 20,
      offset: 0,
    });
    expect(document.body.textContent).toContain("这张表谁负责？");
    expect(document.body.textContent).toContain("回帖（2）");
    wrapper.unmount();
  });

  it("发起会话：createThread 携带 about entityLink + message", async () => {
    vi.mocked(createThread).mockResolvedValueOnce({ id: "th1" } as never);
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();

    const textarea = document.body.querySelector(
      '[data-testid="new-thread-input"]'
    ) as HTMLTextAreaElement;
    textarea.value = "首帖内容";
    textarea.dispatchEvent(new Event("input"));
    await flushPromises();
    (document.body.querySelector('[data-testid="create-thread-button"]') as HTMLElement).click();
    await flushPromises();
    await flushPromises();

    expect(vi.mocked(createThread)).toHaveBeenCalledWith({
      about: "<#E::table::svc.db.schema.tbl>",
      message: "首帖内容",
    });
    wrapper.unmount();
  });

  it("展开线程懒加载帖子；回帖后 postsCount 递增", async () => {
    vi.mocked(listThreads).mockResolvedValue([
      {
        id: "th1",
        type: "Conversation",
        about: "<#E::table::t>",
        entityType: "table",
        entityId: "e1",
        message: "讨论",
        postsCount: 0,
        resolved: false,
        createdBy: "u2",
      },
    ]);
    vi.mocked(listThreadPosts).mockResolvedValueOnce([]);
    vi.mocked(addThreadPost).mockResolvedValueOnce({ id: "p1" } as never);
    vi.mocked(listThreadPosts).mockResolvedValueOnce([
      {
        id: "p1",
        threadId: "th1",
        message: "回帖一",
        reactions: [],
        createdBy: "u1",
      },
    ]);
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();

    (document.body.querySelector('[data-testid="toggle-thread-th1"]') as HTMLElement).click();
    await flushPromises();
    expect(listThreadPosts).toHaveBeenCalledWith("th1");
    expect(document.body.textContent).toContain("暂无回帖");

    const replyInput = document.body.querySelector(
      '[data-testid="reply-input-th1"]'
    ) as HTMLInputElement;
    replyInput.value = "回帖一";
    replyInput.dispatchEvent(new Event("input"));
    await flushPromises();
    (document.body.querySelector('[data-testid="reply-button-th1"]') as HTMLElement).click();
    await flushPromises();
    await flushPromises();

    expect(vi.mocked(addThreadPost)).toHaveBeenCalledWith("th1", "回帖一");
    expect(document.body.textContent).toContain("回帖一");
    // postsCount 同事务 +1（卡片徽标更新）
    expect(document.body.textContent).toContain("回帖（1）");
    wrapper.unmount();
  });

  it("本人线程渲染删除入口；删帖走 deleteThreadPost", async () => {
    // once 队列优先于 default：按调用序注册（初始加载 → 展开回帖 → 删帖后刷新 → 删线程后刷新）
    vi.mocked(listThreads)
      .mockReset()
      .mockResolvedValueOnce([
        {
          id: "th1",
          type: "Conversation",
          about: "<#E::table::t>",
          entityType: "table",
          entityId: "e1",
          message: "我的会话",
          postsCount: 1,
          resolved: false,
          createdBy: "u1",
        },
      ]);
    vi.mocked(listThreadPosts)
      .mockReset()
      .mockResolvedValueOnce([
        { id: "p1", threadId: "th1", message: "我的回帖", reactions: [], createdBy: "u1" },
      ])
      .mockResolvedValueOnce([]);
    vi.mocked(deleteThreadPost).mockResolvedValueOnce(undefined);
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();

    (document.body.querySelector('[data-testid="toggle-thread-th1"]') as HTMLElement).click();
    await flushPromises();
    (document.body.querySelector('[data-testid="delete-post-p1"]') as HTMLElement).click();
    await flushPromises();
    await flushPromises();
    expect(vi.mocked(deleteThreadPost)).toHaveBeenCalledWith("p1");

    vi.mocked(deleteThread).mockResolvedValueOnce(undefined);
    vi.mocked(listThreads).mockResolvedValueOnce([]);
    (document.body.querySelector('[data-testid="delete-thread-th1"]') as HTMLElement).click();
    await flushPromises();
    await flushPromises();
    expect(vi.mocked(deleteThread)).toHaveBeenCalledWith("th1");
    wrapper.unmount();
  });
});
