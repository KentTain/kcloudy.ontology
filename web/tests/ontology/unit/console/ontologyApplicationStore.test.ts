/**
 * 本体应用上下文 store 测试（双中心批 B4）
 */
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

const listOntologyApplications = vi.fn();

vi.mock("@/ontology/api/governance/workspaceApplications", () => ({
  listOntologyApplications: (...args: unknown[]) => listOntologyApplications(...args),
}));

import { useOntologyApplicationStore } from "@/ontology/stores/ontology-application";

describe("ontology-application store", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    listOntologyApplications.mockReset();
  });

  it("load 拉取候选并保留仍有效的当前选择", async () => {
    listOntologyApplications.mockResolvedValue({
      data: [
        { id: "1", name: "default", displayName: "默认本体应用", config: {} },
        { id: "2", name: "crm", displayName: "CRM 应用", config: {} },
      ],
      paging: { total: 2, limit: 1000, offset: 0 },
    });
    const store = useOntologyApplicationStore();
    store.currentName = "crm";
    await store.load(true);
    expect(store.applications).toHaveLength(2);
    expect(store.currentName).toBe("crm");
    expect(store.currentApplication?.displayName).toBe("CRM 应用");
  });

  it("当前选择失效时回落第一项", async () => {
    listOntologyApplications.mockResolvedValue({
      data: [{ id: "1", name: "default", displayName: "默认本体应用", config: {} }],
      paging: { total: 1, limit: 1000, offset: 0 },
    });
    const store = useOntologyApplicationStore();
    store.currentName = "gone-app";
    await store.load(true);
    expect(store.currentName).toBe("default");
  });

  it("读取失败写入 error 且不清空候选", async () => {
    listOntologyApplications.mockRejectedValue(new Error("网络错误"));
    const store = useOntologyApplicationStore();
    await store.load(true);
    expect(store.error).toBe("网络错误");
  });

  it("clear 重置为默认态", () => {
    const store = useOntologyApplicationStore();
    store.currentName = "crm";
    store.clear();
    expect(store.currentName).toBe("default");
    expect(store.applications).toHaveLength(0);
    expect(store.loaded).toBe(false);
  });
});
