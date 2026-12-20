/**
 * 连接配置 tab 单元测试（C2 任务 3.2）
 * 掩码展示不泄露明文 / 仅回写变更键 / 新增键 / 重复键拒绝 / 只读门控
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/shared/entityEngine", () => ({
  patchEntityByName: vi.fn(),
}));

import { patchEntityByName } from "@/ontology/api/shared/entityEngine";
import EntityConnectionTab from "@/ontology/components/detail/EntityConnectionTab.vue";

const entityFixture = {
  id: "s1",
  name: "pg-crm",
  fullyQualifiedName: "pg-crm",
  version: 1,
  serviceType: "Postgres",
  connection: {
    config: {
      host: "db.internal",
      port: 5432,
      password: "******",
    },
  },
};

function mountTab(props: Record<string, unknown> = {}) {
  return mount(EntityConnectionTab, {
    props: {
      collection: "databaseServices",
      fqn: "pg-crm",
      entity: entityFixture,
      canEdit: true,
      ...props,
    },
  });
}

describe("EntityConnectionTab 连接配置 tab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(patchEntityByName).mockResolvedValue({ id: "s1", version: 2 } as never);
  });

  it("敏感键前端二次掩码，不出现明文凭证", () => {
    const wrapper = mountTab({
      entity: {
        ...entityFixture,
        connection: { config: { host: "db.internal", password: "super-secret" } },
      },
    });
    expect(wrapper.text()).toContain("db.internal");
    expect(wrapper.text()).not.toContain("super-secret");
    expect(wrapper.find('[data-testid="connection-config-value-password"]').text()).toBe("******");
  });

  it("编辑保存仅回写变更键，掩码字面量与未变更键不落库", async () => {
    const wrapper = mountTab();
    await wrapper.find('[data-testid="connection-edit"]').trigger("click");
    await wrapper.find('[data-testid="connection-config-input-host"] input').setValue("new-host");
    await wrapper.find('[data-testid="connection-save"]').trigger("click");
    await flushPromises();

    expect(patchEntityByName).toHaveBeenCalledTimes(1);
    expect(patchEntityByName).toHaveBeenCalledWith("databaseServices", "pg-crm", [
      { op: "add", path: "/connection/config/host", value: "new-host" },
    ]);
    expect(wrapper.emitted("refreshed")).toHaveLength(1);
  });

  it("新增键值随保存提交", async () => {
    const wrapper = mountTab();
    await wrapper.find('[data-testid="connection-edit"]').trigger("click");
    await wrapper.find('[data-testid="connection-key-input"] input').setValue("apiKey");
    await wrapper.find('[data-testid="connection-value-input"] input').setValue("k-1");
    await wrapper.find('[data-testid="connection-save"]').trigger("click");
    await flushPromises();

    expect(patchEntityByName).toHaveBeenCalledWith("databaseServices", "pg-crm", [
      { op: "add", path: "/connection/config/apiKey", value: "k-1" },
    ]);
  });

  it("重复键拒绝保存", async () => {
    const wrapper = mountTab();
    await wrapper.find('[data-testid="connection-edit"]').trigger("click");
    await wrapper.find('[data-testid="connection-key-input"] input').setValue("host");
    await wrapper.find('[data-testid="connection-save"]').trigger("click");
    await flushPromises();

    expect(patchEntityByName).not.toHaveBeenCalled();
    expect(wrapper.find('[data-testid="connection-error"]').text()).toContain("已存在");
  });

  it("取消编辑不发起请求", async () => {
    const wrapper = mountTab();
    await wrapper.find('[data-testid="connection-edit"]').trigger("click");
    await wrapper.find('[data-testid="connection-config-input-host"] input').setValue("x");
    await wrapper.find('[data-testid="connection-cancel"]').trigger("click");
    await wrapper.find('[data-testid="connection-edit"]').trigger("click");
    await wrapper.find('[data-testid="connection-save"]').trigger("click");
    await flushPromises();

    expect(patchEntityByName).not.toHaveBeenCalled();
  });

  it("canEdit=false 不渲染编辑入口", () => {
    const wrapper = mountTab({ canEdit: false });
    expect(wrapper.find('[data-testid="connection-edit"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="connection-config-value-host"]').exists()).toBe(true);
  });
});
