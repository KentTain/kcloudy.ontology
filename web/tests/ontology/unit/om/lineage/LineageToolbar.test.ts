import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import LineageToolbar from "@/ontology/components/om/lineage/LineageToolbar.vue";

const mocks = vi.hoisted(() => ({
  isAdmin: true,
  searchEntities: vi.fn(),
  storeState: {
    entity: { entityType: "table" } as Record<string, unknown> | undefined,
    entityFqn: "",
    entityType: "",
    isEditMode: false,
    platformView: "None",
    savingLineage: false,
  },
  toastError: vi.fn(),
}));

vi.mock("@/ontology/stores/metadata-lineage.store", () => ({
  useMetadataLineageStore: () => ({
    ...mocks.storeState,
    searchEntities: mocks.searchEntities,
  }),
}));

vi.mock("@/ontology/stores/metadata-user.store", () => ({
  useMetadataUserStore: () => ({
    get user() {
      return mocks.isAdmin ? { isAdmin: true } : { isAdmin: false, roles: [] };
    },
  }),
}));

vi.mock("vue-sonner", () => ({
  toast: {
    error: mocks.toastError,
  },
}));

vi.mock("@/components/common/form/universal-select/UniversalSelect.vue", async () => {
  const { defineComponent, h } = await import("vue");

  const UniversalSelectStub = defineComponent({
    emits: ["update:modelValue", "search", "loadMore"],
    name: "UniversalSelect",
    props: {
      clearable: Boolean,
      disabled: Boolean,
      hasMore: Boolean,
      loading: Boolean,
      modelValue: [Array, Object, null],
      options: {
        default: () => [],
        type: Array,
      },
    },
    setup() {
      return () => h("div", { "data-testid": "entity-select" });
    },
  });

  // index.ts 经 default 导出消费，统一入口 named 消费亦存在——两键同stub
  return { default: UniversalSelectStub, UniversalSelect: UniversalSelectStub };
});

const firstAsset = {
  displayName: "Orders",
  entityType: "table",
  fullyQualifiedName: "sample.ecommerce.orders",
  id: "table-1",
  name: "orders",
};

const secondAsset = {
  displayName: "Customers",
  entityType: "table",
  fullyQualifiedName: "sample.ecommerce.customers",
  id: "table-2",
  name: "customers",
};

describe("LineageToolbar", () => {
  beforeEach(() => {
    vi.useRealTimers();
    mocks.searchEntities.mockReset();
    mocks.toastError.mockReset();
    mocks.isAdmin = true;
    mocks.storeState.entity = { entityType: "table" };
    mocks.storeState.entityFqn = "";
    mocks.storeState.entityType = "";
    mocks.storeState.isEditMode = false;
    mocks.storeState.platformView = "None";
    mocks.storeState.savingLineage = false;
  });

  it("loads the next page on demand and merges entity options", async () => {
    mocks.searchEntities
      .mockResolvedValueOnce({ items: [firstAsset], total: 21 })
      .mockResolvedValueOnce({ items: [secondAsset], total: 21 });

    const wrapper = mount(LineageToolbar);
    await flushPromises();

    const select = wrapper.findComponent({ name: "UniversalSelect" });
    expect(mocks.searchEntities).toHaveBeenCalledWith(
      "",
      expect.objectContaining({ page: 1, size: 20 })
    );
    expect(select.props("hasMore")).toBe(true);

    await select.vm.$emit("loadMore");
    await flushPromises();

    expect(mocks.searchEntities).toHaveBeenLastCalledWith(
      "",
      expect.objectContaining({ page: 2, size: 20 })
    );
    expect(
      (select.props("options") as Array<{ value: string }>).map((option) => option.value)
    ).toEqual(["table-1", "table-2"]);
    expect(select.props("hasMore")).toBe(false);
  });

  it("debounces searches and restarts pagination from the first page", async () => {
    vi.useFakeTimers();
    mocks.searchEntities.mockResolvedValue({ items: [], total: 0 });

    const wrapper = mount(LineageToolbar);
    await flushPromises();
    mocks.searchEntities.mockClear();

    wrapper.findComponent({ name: "UniversalSelect" }).vm.$emit("search", " orders ");
    await vi.advanceTimersByTimeAsync(299);
    expect(mocks.searchEntities).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(1);
    await flushPromises();

    expect(mocks.searchEntities).toHaveBeenCalledWith(
      "orders",
      expect.objectContaining({ page: 1, size: 20 })
    );
  });

  it("emits the selected asset and emits null when cleared", async () => {
    mocks.searchEntities.mockResolvedValue({ items: [firstAsset], total: 1 });
    const wrapper = mount(LineageToolbar);
    await flushPromises();

    const select = wrapper.findComponent({ name: "UniversalSelect" });
    const [option] = select.props("options") as Array<{ asset: typeof firstAsset }>;
    await select.vm.$emit("update:modelValue", option);
    await select.vm.$emit("update:modelValue", null);

    expect(wrapper.emitted("selectEntity")).toEqual([[firstAsset], [null]]);
  });

  it("does not emit a null selection when no option was chosen before", async () => {
    mocks.searchEntities.mockResolvedValue({ items: [firstAsset], total: 1 });
    const wrapper = mount(LineageToolbar);
    await flushPromises();

    const select = wrapper.findComponent({ name: "UniversalSelect" });
    await select.vm.$emit("update:modelValue", null);
    expect(wrapper.emitted("selectEntity")).toBeUndefined();

    const [option] = select.props("options") as Array<{ asset: typeof firstAsset }>;
    await select.vm.$emit("update:modelValue", option);
    await select.vm.$emit("update:modelValue", null);
    expect(wrapper.emitted("selectEntity")).toEqual([[firstAsset], [null]]);
  });

  it("gates the edit button by entity selection and admin projection", async () => {
    mocks.searchEntities.mockResolvedValue({ items: [], total: 0 });

    const withoutEntity = mount(LineageToolbar);
    await flushPromises();
    expect(withoutEntity.findAll("button").some((button) => button.text().includes("编辑"))).toBe(
      false
    );

    mocks.storeState.entityFqn = "sample.ecommerce.orders";
    mocks.isAdmin = false;
    const withoutPermission = mount(LineageToolbar);
    await flushPromises();
    expect(
      withoutPermission.findAll("button").some((button) => button.text().includes("编辑"))
    ).toBe(false);

    mocks.isAdmin = true;
    const permitted = mount(LineageToolbar);
    await flushPromises();
    const editButton = permitted.findAll("button").find((button) => button.text().includes("编辑"));
    expect(editButton).toBeDefined();
    await editButton!.trigger("click");
    expect(permitted.emitted("toggleEdit")).toBeTruthy();
  });

  it("switches to edit actions and disables entity search while editing", async () => {
    mocks.searchEntities.mockResolvedValue({ items: [], total: 0 });
    mocks.storeState.entityFqn = "sample.ecommerce.orders";
    mocks.storeState.isEditMode = true;

    const wrapper = mount(LineageToolbar);
    await flushPromises();

    const buttonTexts = wrapper.findAll("button").map((button) => button.text());
    expect(buttonTexts.some((text) => text.includes("添加实体"))).toBe(true);
    expect(buttonTexts.some((text) => text.includes("保存"))).toBe(true);
    expect(buttonTexts.some((text) => text.includes("取消"))).toBe(true);
    expect(buttonTexts.some((text) => text.includes("刷新"))).toBe(false);
    expect(wrapper.findComponent({ name: "UniversalSelect" }).props("disabled")).toBe(true);

    await wrapper
      .findAll("button")
      .find((button) => button.text().includes("保存"))!
      .trigger("click");
    await wrapper
      .findAll("button")
      .find((button) => button.text().includes("取消"))!
      .trigger("click");
    await wrapper
      .findAll("button")
      .find((button) => button.text().includes("添加实体"))!
      .trigger("click");

    expect(wrapper.emitted("save")).toBeTruthy();
    expect(wrapper.emitted("cancel")).toBeTruthy();
    expect(wrapper.emitted("addEntity")).toBeTruthy();
  });
});
