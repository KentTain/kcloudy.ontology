import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";

import { metadataClient } from "@/ontology/api/om";
import DomainAssetPickerDialog from "@/ontology/components/om/data-marketplace/domain/DomainAssetPickerDialog.vue";

vi.mock("vue-sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();
  return {
    ...actual,
    metadataClient: {
      api: {
        domain: {
          addAssetsToDomain: vi.fn(async () => ({})),
        },
      },
    },
  };
});

const AssetSelectionModalStub = defineComponent({
  emits: ["submit", "update:open"],
  name: "AssetSelectionModal",
  props: {
    excludedEntityTypes: Array,
    open: Boolean,
    queryFilter: Object,
    searchIndex: String,
    submitting: Boolean,
    title: String,
  },
  setup(_props, { emit }) {
    return () =>
      h(
        "button",
        {
          "data-testid": "submit",
          onClick: () =>
            emit("submit", [
              {
                displayName: "Orders",
                entityType: "table",
                fullyQualifiedName: "service.database.orders",
                glossaryTerms: [],
                id: "asset-id",
                name: "orders",
                owners: [],
                raw: {},
                tags: [],
              },
            ]),
        },
        "提交"
      );
  },
});

describe("DomainAssetPickerDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("uses the shared selection modal and adds assets through the domain API", async () => {
    const wrapper = mount(DomainAssetPickerDialog, {
      global: { stubs: { AssetSelectionModal: AssetSelectionModalStub } },
      props: {
        domain: {
          displayName: "销售域",
          fullyQualifiedName: "Business.Sales",
          id: "domain-id",
          name: "Sales",
        },
        open: true,
      },
    });

    const modal = wrapper.getComponent(AssetSelectionModalStub);
    expect(modal.props("searchIndex")).toBe("all");
    expect(modal.props("excludedEntityTypes")).toEqual([]);
    expect(modal.props("queryFilter")).toEqual({
      query: {
        bool: {
          must: [
            { bool: { must_not: [{ term: { "domains.fullyQualifiedName": "Business.Sales" } }] } },
            { bool: { must_not: [{ terms: { entityType: ["tableColumn"] } }] } },
          ],
        },
      },
    });

    await wrapper.get('[data-testid="submit"]').trigger("click");
    await flushPromises();

    expect(metadataClient.api.domain.addAssetsToDomain).toHaveBeenCalledWith("Business.Sales", {
      assets: [expect.objectContaining({ id: "asset-id", type: "table" })],
    });
    expect(wrapper.emitted("update:open")).toContainEqual([false]);
    expect(wrapper.emitted("saved")).toHaveLength(1);
  });
});
