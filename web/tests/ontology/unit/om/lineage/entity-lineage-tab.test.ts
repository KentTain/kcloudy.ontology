import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia, type Pinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import EntityLineageTab from "@/ontology/components/om/settings/services/common/lineage/EntityLineageTab.vue";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";

vi.mock("vue-sonner", () => ({
  toast: { error: vi.fn(), info: vi.fn(), success: vi.fn(), warning: vi.fn() },
}));

let pinia: Pinia;

function mountTab(fqn: string) {
  return mount(EntityLineageTab, {
    global: {
      plugins: [pinia],
      stubs: {
        LineageCanvas: true,
        LineageConfigDialog: true,
        LineageEdgeDrawer: true,
        LineageExportDialog: true,
        LineageImpactTable: true,
        LineageLayers: true,
        LineageNodeDrawer: true,
        EntityLineageToolbar: true,
      },
    },
    props: {
      entityType: "table",
      permissions: { EditLineage: true, ViewAll: true },
      table: { fullyQualifiedName: fqn, id: "t-new", name: "new" },
    },
  });
}

describe("EntityLineageTab 实体切换的编辑态处置", () => {
  beforeEach(() => {
    pinia = createPinia();
    setActivePinia(pinia);
  });

  it("挂载时残留其他实体的编辑会话：退出编辑并加载新实体血缘", async () => {
    const store = useMetadataLineageStore();
    store.entityType = "table";
    store.entityFqn = "db.old";
    store.isEditMode = true;
    const loadSpy = vi.spyOn(store, "loadEntityLineage").mockResolvedValue();

    mountTab("db.new");
    await flushPromises();

    // 编辑守卫会拦截新实体加载，残留会话必须先退出
    expect(store.isEditMode).toBe(false);
    expect(loadSpy).toHaveBeenCalledWith("table", "db.new");
  });

  it("编辑态且血缘已是当前实体：静默跳过重载，保持编辑会话", async () => {
    const store = useMetadataLineageStore();
    store.entityType = "table";
    store.entityFqn = "db.current";
    store.isEditMode = true;
    const loadSpy = vi.spyOn(store, "loadEntityLineage").mockResolvedValue();

    mountTab("db.current");
    await flushPromises();

    expect(store.isEditMode).toBe(true);
    expect(loadSpy).not.toHaveBeenCalled();
  });

  it("非编辑态切换实体：正常触发加载", async () => {
    const store = useMetadataLineageStore();
    store.entityFqn = "";
    store.isEditMode = false;
    const loadSpy = vi.spyOn(store, "loadEntityLineage").mockResolvedValue();

    mountTab("db.any");
    await flushPromises();

    expect(store.isEditMode).toBe(false);
    expect(loadSpy).toHaveBeenCalledWith("table", "db.any");
  });
});
