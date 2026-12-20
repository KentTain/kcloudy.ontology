/**
 * 公告域前端单元测试（C10 余项 B1 尾巴，组 3）：
 * API 契约（list 读 .data ?? [] / create epoch ms 体 / delete 路径）、
 * Banner active 展示与删除门控（仅发布人）、发布弹窗必填校验与提交体。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/framework/api/client", () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
}));

vi.mock("@/framework/utils/feedback", () => ({
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
}));

import DateInput from "@/components/common/form/date-input/DateInput.vue";
import { apiClient } from "@/framework/api/client";
import { useUserStore } from "@/framework/stores";
import {
  createAnnouncement,
  deleteAnnouncement,
  listAnnouncements,
} from "@/ontology/api/collaboration/announcements";
import AnnouncementBanner from "@/ontology/components/collaboration/AnnouncementBanner.vue";
import AnnouncementFormDialog from "@/ontology/components/collaboration/AnnouncementFormDialog.vue";

const LINK = "<#E::table::pg.crm.public.orders>";

function announcementFixture(overrides: Record<string, unknown> = {}) {
  return {
    id: "ann-1",
    name: "maintenance",
    displayName: "维护公告",
    description: "今晚停机升级",
    entityLink: LINK,
    entityType: "table",
    entityId: "e1",
    startTime: 1,
    endTime: 2,
    status: "Active",
    createdBy: "u1",
    ...overrides,
  };
}

function setCurrentUser(id: string) {
  useUserStore().setUserInfo({
    id,
    username: id,
    nickname: id,
    roles: [],
    permissions: [],
  });
}

/** Modal 内容 teleport 到 body：输入框经 body 定位，原生 input 事件回填 v-model */
function bodyInput(testId: string): HTMLInputElement {
  const input = document.body.querySelector<HTMLInputElement>(`[data-testid="${testId}"] input`);
  expect(input, `输入框 ${testId} 应渲染`).toBeTruthy();
  return input!;
}

async function fillBodyInput(testId: string, value: string) {
  const input = bodyInput(testId);
  input.value = value;
  input.dispatchEvent(new Event("input"));
  await flushPromises();
}

/** Modal footer 按钮按全文精确匹配（teleport 后扫 body） */
function findFooterButton(label: string): HTMLElement {
  const button = Array.from(document.body.querySelectorAll("button")).find(
    (item) => item.textContent?.trim() === label
  );
  expect(button, `按钮「${label}」应渲染`).toBeTruthy();
  return button!;
}

describe("announcements API 契约", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("listAnnouncements 透传 entityLink/active 并读 .data ?? []", async () => {
    vi.mocked(apiClient.get).mockResolvedValue({
      data: [announcementFixture()],
      paging: { total: 1 },
    });
    const rows = await listAnnouncements({ entityLink: LINK, active: true });
    expect(apiClient.get).toHaveBeenCalledWith("/ontology/api/v1/announcements", {
      params: { entityLink: LINK, active: true },
    });
    expect(rows).toHaveLength(1);
    expect(rows[0].displayName).toBe("维护公告");
  });

  it("body 无 data 键回退空数组（后端空列表防御）", async () => {
    vi.mocked(apiClient.get).mockResolvedValue(undefined);
    expect(await listAnnouncements({ entityLink: LINK })).toEqual([]);
  });

  it("createAnnouncement POST 裸体（epoch ms 数字直传）", async () => {
    vi.mocked(apiClient.post).mockResolvedValue(announcementFixture());
    await createAnnouncement({
      name: "maintenance",
      entityLink: LINK,
      startTime: 1000,
      endTime: 2000,
    });
    expect(apiClient.post).toHaveBeenCalledWith("/ontology/api/v1/announcements", {
      name: "maintenance",
      entityLink: LINK,
      startTime: 1000,
      endTime: 2000,
    });
  });

  it("deleteAnnouncement 走 id 路径", async () => {
    vi.mocked(apiClient.delete).mockResolvedValue({ deleted: "ann-1" });
    await deleteAnnouncement("ann-1");
    expect(apiClient.delete).toHaveBeenCalledWith("/ontology/api/v1/announcements/ann-1");
  });
});

describe("AnnouncementBanner 详情页公告横幅", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setActivePinia(createPinia());
    document.body.innerHTML = "";
  });

  it("渲染 active 公告；非发布人不渲染删除键", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    setCurrentUser("u9");
    vi.mocked(apiClient.get).mockResolvedValue({
      data: [announcementFixture()],
      paging: { total: 1 },
    });
    const wrapper = mount(AnnouncementBanner, {
      props: { entityLink: LINK },
      global: { plugins: [pinia] },
    });
    await flushPromises();
    expect(apiClient.get).toHaveBeenCalledWith("/ontology/api/v1/announcements", {
      params: { entityLink: LINK, active: true },
    });
    expect(wrapper.find('[data-testid="announcement-item-0"]').text()).toContain("维护公告");
    expect(wrapper.find('[data-testid="announcement-item-0"]').text()).toContain("今晚停机升级");
    expect(wrapper.find('[data-testid="announcement-delete-0"]').exists()).toBe(false);
    wrapper.unmount();
  });

  it("发布人删除：调 delete 后本地移除横幅", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    setCurrentUser("u1");
    vi.mocked(apiClient.get).mockResolvedValue({
      data: [announcementFixture(), announcementFixture({ id: "ann-2", displayName: "第二条" })],
      paging: { total: 2 },
    });
    vi.mocked(apiClient.delete).mockResolvedValue({ deleted: "ann-1" });
    const wrapper = mount(AnnouncementBanner, {
      props: { entityLink: LINK },
      global: { plugins: [pinia] },
    });
    await flushPromises();
    expect(wrapper.findAll('[data-testid^="announcement-item-"]')).toHaveLength(2);
    await wrapper.find('[data-testid="announcement-delete-0"]').trigger("click");
    await flushPromises();
    expect(apiClient.delete).toHaveBeenCalledWith("/ontology/api/v1/announcements/ann-1");
    expect(wrapper.findAll('[data-testid^="announcement-item-"]')).toHaveLength(1);
    expect(wrapper.text()).toContain("第二条");
    wrapper.unmount();
  });

  it("refresh-key 变化重新拉取（发布成功后刷新）", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    setCurrentUser("u9");
    vi.mocked(apiClient.get).mockResolvedValue({ data: [], paging: { total: 0 } });
    const wrapper = mount(AnnouncementBanner, {
      props: { entityLink: LINK, refreshKey: 0 },
      global: { plugins: [pinia] },
    });
    await flushPromises();
    expect(wrapper.find('[data-testid="announcement-banner"]').exists()).toBe(false);
    vi.mocked(apiClient.get).mockResolvedValue({
      data: [announcementFixture()],
      paging: { total: 1 },
    });
    await wrapper.setProps({ refreshKey: 1 });
    await flushPromises();
    expect(apiClient.get).toHaveBeenCalledTimes(2);
    expect(wrapper.find('[data-testid="announcement-item-0"]').exists()).toBe(true);
    wrapper.unmount();
  });
});

describe("AnnouncementFormDialog 发布公告弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setActivePinia(createPinia());
    document.body.innerHTML = "";
  });

  function mountDialog() {
    return mount(AnnouncementFormDialog, {
      props: {
        open: true,
        entityType: "table",
        entityFqn: "pg.crm.public.orders",
      },
      attachTo: document.body,
    });
  }

  it("必填校验：缺名称/日期报错且不提交", async () => {
    vi.mocked(apiClient.post).mockResolvedValue(announcementFixture());
    const wrapper = mountDialog();
    await flushPromises();
    findFooterButton("发布公告").click();
    await flushPromises();
    const error = document.body.querySelector('[data-testid="announcement-form-error"]');
    expect(error?.textContent).toContain("公告名称");
    expect(apiClient.post).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("提交体：名称 + entityLink + 日期 yyyy-mm-dd 转 epoch ms；成功后 emit created", async () => {
    vi.mocked(apiClient.post).mockResolvedValue(announcementFixture());
    const wrapper = mountDialog();
    await flushPromises();
    await fillBodyInput("announcement-name-input", "维护");
    const dateInputs = wrapper.findAllComponents(DateInput);
    expect(dateInputs.length).toBeGreaterThanOrEqual(2);
    dateInputs[0].vm.$emit("update:modelValue", "2026-10-01");
    dateInputs[1].vm.$emit("update:modelValue", "2026-10-02");
    await flushPromises();
    findFooterButton("发布公告").click();
    await flushPromises();
    expect(apiClient.post).toHaveBeenCalledWith("/ontology/api/v1/announcements", {
      name: "维护",
      entityLink: LINK,
      startTime: new Date("2026-10-01").getTime(),
      endTime: new Date("2026-10-02").getTime(),
    });
    expect(wrapper.emitted("created")).toHaveLength(1);
    wrapper.unmount();
  });
});
