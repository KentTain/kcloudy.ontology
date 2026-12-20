import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent } from "vue";
import type { FkCandidatesResponse, FkConfirmResponse } from "@/ontology/api/om";
import FkCandidateDrawer from "@/ontology/components/om/lineage/FkCandidateDrawer.vue";

const mocks = vi.hoisted(() => ({
  confirmFkCandidates: vi.fn(),
  confirmDialog: vi.fn(),
  fetchFkCandidates: vi.fn(),
  hasPermission: vi.fn(),
  removeFkEdges: vi.fn(),
  storeState: {
    entityFqn: "sample.ecommerce.orders",
    fkCandidates: undefined as FkCandidatesResponse | undefined,
    fkCandidatesLoading: false,
    fkConfirming: false,
  },
  toastError: vi.fn(),
  toastInfo: vi.fn(),
  toastSuccess: vi.fn(),
}));

vi.mock("@/ontology/stores/metadata-lineage.store", () => ({
  useMetadataLineageStore: () => ({
    ...mocks.storeState,
    confirmFkCandidates: mocks.confirmFkCandidates,
    fetchFkCandidates: mocks.fetchFkCandidates,
    removeFkEdges: mocks.removeFkEdges,
  }),
}));

vi.mock("@/framework/stores", () => ({
  useUserStore: () => ({
    hasPermission: mocks.hasPermission,
  }),
}));

vi.mock("vue-sonner", () => ({
  toast: {
    error: mocks.toastError,
    info: mocks.toastInfo,
    success: mocks.toastSuccess,
  },
}));

const passthrough = { template: "<div><slot /></div>" };

// 行内 Checkbox 传入动态 data-testid 会覆盖 stub 根元素同属性——测试按业务 testid 定位
const CheckboxStub = defineComponent({
  emits: ["update:modelValue"],
  name: "Checkbox",
  props: { modelValue: { default: false, type: Boolean } },
  template: `<button type="button" @click="$emit('update:modelValue', !modelValue)" />`,
});

const NEW_CHECK =
  '[data-testid="fk-candidate-check-sample.ecommerce.customers|sample.ecommerce.orders"]';

function mountDrawer() {
  return mount(FkCandidateDrawer, {
    global: {
      stubs: {
        Checkbox: CheckboxStub,
        Drawer: passthrough,
        DrawerContent: passthrough,
        DrawerDescription: passthrough,
        DrawerHeader: passthrough,
        DrawerTitle: passthrough,
      },
    },
    props: { open: true },
  });
}

const sample: FkCandidatesResponse = {
  candidates: [
    {
      constraintColumns: ["sample.ecommerce.orders.customer_id"],
      from: { fqn: "sample.ecommerce.customers", name: "customers" },
      key: "sample.ecommerce.customers|sample.ecommerce.orders",
      referredColumns: ["sample.ecommerce.customers.id"],
      status: "new",
      to: { fqn: "sample.ecommerce.orders", name: "orders" },
    },
    {
      constraintColumns: ["sample.crm.billing.order_id"],
      from: { fqn: "sample.ecommerce.orders", name: "orders" },
      key: "sample.ecommerce.orders|sample.crm.billing",
      referredColumns: ["sample.crm.billing.id"],
      status: "linked",
      to: { fqn: "sample.crm.billing", name: "billing" },
    },
    {
      constraintColumns: ["sample.ecommerce.selfref.parent_id"],
      from: { fqn: "sample.ecommerce.selfref", name: "selfref" },
      key: "sample.ecommerce.selfref|sample.ecommerce.selfref",
      reason: "自引用外键（自环）",
      referredColumns: ["sample.ecommerce.selfref.parent_id"],
      status: "invalid",
      to: { fqn: "sample.ecommerce.selfref", name: "selfref" },
    },
  ],
  service: null,
  summary: { invalid: 1, linked: 1, new: 1 },
};

describe("FkCandidateDrawer", () => {
  beforeEach(() => {
    mocks.confirmDialog = vi.fn();
    vi.stubGlobal("confirm", mocks.confirmDialog);
    mocks.confirmFkCandidates.mockReset();
    mocks.fetchFkCandidates.mockReset().mockResolvedValue(undefined);
    mocks.hasPermission.mockReset().mockReturnValue(true);
    mocks.removeFkEdges.mockReset().mockResolvedValue(0);
    mocks.toastError.mockReset();
    mocks.toastInfo.mockReset();
    mocks.toastSuccess.mockReset();
    mocks.storeState.entityFqn = "sample.ecommerce.orders";
    mocks.storeState.fkCandidates = undefined;
    mocks.storeState.fkCandidatesLoading = false;
    mocks.storeState.fkConfirming = false;
  });

  it("loads candidates on open, defaults checks to new items and renders statuses", async () => {
    mocks.storeState.fkCandidates = sample;
    const wrapper = mountDrawer();
    await flushPromises();

    expect(mocks.fetchFkCandidates).toHaveBeenCalledWith("sample");
    expect(wrapper.find('[data-testid="fk-candidate-new"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="fk-candidate-linked"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="fk-candidate-invalid"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("自引用外键（自环）");
    expect(wrapper.find('[data-testid="fk-summary-new"]').text()).toContain("1");

    const confirmButton = wrapper.find('[data-testid="fk-candidate-confirm"]');
    expect(confirmButton.text()).toContain("1");
    expect(confirmButton.attributes("disabled")).toBeUndefined();
  });

  it("confirms only checked non-invalid items and reports per-item results", async () => {
    mocks.storeState.fkCandidates = sample;
    const response: FkConfirmResponse = {
      results: [
        { key: "sample.ecommerce.customers|sample.ecommerce.orders", result: "created" },
        {
          key: "sample.ecommerce.orders|sample.crm.billing",
          result: "error",
          detail: "候选已失效",
        },
      ],
      summary: { created: 1, error: 1, merged: 0 },
    };
    mocks.confirmFkCandidates.mockResolvedValue(response);

    const wrapper = mountDrawer();
    await flushPromises();

    const checkboxes = wrapper.find('[data-testid="fk-candidate-check-all"]');
    // 全选框：勾上全部可确认项（new + linked）
    await checkboxes.trigger("click");
    await wrapper.find('[data-testid="fk-candidate-confirm"]').trigger("click");
    await flushPromises();

    expect(mocks.confirmFkCandidates).toHaveBeenCalledWith([
      { fromFqn: "sample.ecommerce.customers", toFqn: "sample.ecommerce.orders" },
      { fromFqn: "sample.ecommerce.orders", toFqn: "sample.crm.billing" },
    ]);
    expect(mocks.toastSuccess).toHaveBeenCalledWith(expect.stringContaining("已创建血缘"));
    expect(mocks.toastError).toHaveBeenCalledWith(expect.stringContaining("候选已失效"));
    expect(wrapper.emitted("confirmed")).toBeTruthy();
    expect(mocks.fetchFkCandidates).toHaveBeenCalledTimes(2);
  });

  it("disables confirm when no item is checked", async () => {
    mocks.storeState.fkCandidates = sample;
    mocks.confirmFkCandidates.mockResolvedValue({
      results: [],
      summary: { created: 0, error: 0, merged: 0 },
    });

    const wrapper = mountDrawer();
    await flushPromises();

    // 取消唯一默认勾选（new 行）后确认按钮禁用
    await wrapper.find(NEW_CHECK).trigger("click");
    await flushPromises();

    const confirmButton = wrapper.find('[data-testid="fk-candidate-confirm"]');
    expect(confirmButton.attributes("disabled")).toBeDefined();
  });

  it("does not emit confirmed when the confirm request fails", async () => {
    mocks.storeState.fkCandidates = sample;
    mocks.confirmFkCandidates.mockResolvedValue(null);

    const wrapper = mountDrawer();
    await flushPromises();

    await wrapper.find('[data-testid="fk-candidate-confirm"]').trigger("click");
    await flushPromises();

    expect(wrapper.emitted("confirmed")).toBeUndefined();
    expect(mocks.fetchFkCandidates).toHaveBeenCalledTimes(1);
  });

  it("hides mutation actions without lineage write permission", async () => {
    mocks.hasPermission.mockReturnValue(false);
    const wrapper = mountDrawer();
    await flushPromises();

    expect(wrapper.find('[data-testid="fk-candidate-confirm"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="fk-candidate-remove"]').exists()).toBe(false);
  });

  it("cleans derived edges after a positive dialog confirmation", async () => {
    mocks.storeState.fkCandidates = sample;
    mocks.removeFkEdges.mockResolvedValue(2);
    mocks.confirmDialog.mockReturnValue(true);

    const wrapper = mountDrawer();
    await flushPromises();

    await wrapper.find('[data-testid="fk-candidate-remove"]').trigger("click");
    await flushPromises();

    expect(mocks.confirmDialog).toHaveBeenCalled();
    expect(mocks.removeFkEdges).toHaveBeenCalledWith("sample");
    expect(mocks.toastSuccess).toHaveBeenCalledWith(expect.stringContaining("2"));
    expect(wrapper.emitted("confirmed")).toBeTruthy();
  });

  it("skips cleanup when the dialog is dismissed", async () => {
    mocks.storeState.fkCandidates = sample;
    mocks.confirmDialog.mockReturnValue(false);

    const wrapper = mountDrawer();
    await flushPromises();

    await wrapper.find('[data-testid="fk-candidate-remove"]').trigger("click");
    await flushPromises();

    expect(mocks.removeFkEdges).not.toHaveBeenCalled();
  });
});
