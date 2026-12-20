/**
 * 业务术语·关系类型 Tab 面板（T2 自配置组迁入）单元测试：
 * 挂载拉取关系类型与使用次数、使用次数失败出警告条、
 * canWrite 随 OM 用户 admin 态控制新增按钮。
 */
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { metadataClient } from "@/ontology/api/om";
import GlossaryTermRelationsPanel from "@/ontology/components/om/governance/glossary/GlossaryTermRelationsPanel.vue";

vi.mock("vue-sonner", () => ({ toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn() } }));
vi.mock("@/ontology/composables/useMessageBox", () => ({
  useMessageBox: () => ({ value: undefined }),
}));

const mockUser = { isAdmin: true };
vi.mock("@/ontology/stores/metadata-user.store", () => ({
  useMetadataUserStore: () => ({ user: mockUser }),
}));

vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();
  return {
    ...actual,
    metadataClient: {
      api: {
        settings: {
          getGlossaryTermRelationSettings: vi.fn(),
          getRelationTypeUsageCounts: vi.fn(),
          updateGlossaryTermRelationSettings: vi.fn(),
        },
      },
    },
  };
});

const RELATION_TYPES = [
  { name: "relatedTo", displayName: "关联到", category: "associative", isSystemDefined: true },
  { name: "customRel", displayName: "自定义关系", category: "associative", isSystemDefined: false },
];

function mountPanel() {
  return mount(GlossaryTermRelationsPanel, {
    global: {
      stubs: { DataTable: true, SmartTooltip: true },
    },
  });
}

describe("GlossaryTermRelationsPanel 业务术语·关系类型面板", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUser.isAdmin = true;
    vi.mocked(metadataClient.api.settings.getGlossaryTermRelationSettings).mockResolvedValue({
      relationTypes: RELATION_TYPES,
    } as never);
    vi.mocked(metadataClient.api.settings.getRelationTypeUsageCounts).mockResolvedValue({
      customRel: 0,
    } as never);
  });

  it("挂载时拉取关系类型与使用次数", async () => {
    mountPanel();
    await flushPromises();

    expect(metadataClient.api.settings.getGlossaryTermRelationSettings).toHaveBeenCalled();
    expect(metadataClient.api.settings.getRelationTypeUsageCounts).toHaveBeenCalled();
  });

  it("使用次数加载失败时显示删除禁用警告条", async () => {
    vi.mocked(metadataClient.api.settings.getRelationTypeUsageCounts).mockRejectedValue(
      new Error("usage counts unavailable")
    );
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.text()).toContain("删除操作已暂时禁用");
  });

  it("admin 用户可新增关系类型", async () => {
    const wrapper = mountPanel();
    await flushPromises();

    const createButton = wrapper.find('button[type="button"]:not([disabled])');
    expect(wrapper.text()).toContain("新增关系类型");
    expect(createButton.exists()).toBe(true);
  });

  it("非 admin 用户新增按钮禁用", async () => {
    mockUser.isAdmin = false;
    const wrapper = mountPanel();
    await flushPromises();

    const createButton = wrapper
      .findAll("button")
      .find((button) => button.text().includes("新增关系类型"));
    expect(createButton?.attributes("disabled")).toBeDefined();
  });
});
