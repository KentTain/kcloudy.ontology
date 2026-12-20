import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";

import { metadataClient } from "@/ontology/api/om";
import DomainAssetsTab from "@/ontology/components/om/data-marketplace/domain/DomainAssetsTab.vue";

const refresh = vi.fn(async () => undefined);

vi.mock("vue-sonner", () => ({ toast: { success: vi.fn() } }));

vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();
  return {
    ...actual,
    metadataClient: {
      api: {
        domain: {
          removeAssetsFromDomain: vi.fn(async () => ({})),
        },
        search: {
          query: vi.fn(async () => ({ aggregations: {} })),
        },
      },
    },
  };
});

const AssetManagerStub = defineComponent({
  emits: ["remove"],
  name: "AssetManager",
  props: {
    query: Object,
    showRemoveAction: Boolean,
  },
  setup(props, { emit, expose }) {
    expose({ refresh });
    return () =>
      h(
        "button",
        {
          "data-remove-enabled": String(props.showRemoveAction),
          "data-search-index": String(
            (props.query as { searchIndex?: string } | undefined)?.searchIndex
          ),
          "data-testid": "remove",
          onClick: () =>
            emit("remove", {
              displayName: "Orders",
              entityType: "table",
              fullyQualifiedName: "service.database.orders",
              glossaryTerms: [],
              id: "asset-id",
              name: "orders",
              owners: [],
              raw: {},
              tags: [],
            }),
        },
        "移除"
      );
  },
});

describe("DomainAssetsTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("uses the shared asset manager and removes the selected domain asset", async () => {
    const wrapper = mount(DomainAssetsTab, {
      global: { stubs: { AssetManager: AssetManagerStub } },
      props: { domainFqn: "Business.Sales" },
    });

    await flushPromises();
    const removeButton = wrapper.get('[data-testid="remove"]');
    expect(removeButton.attributes("data-remove-enabled")).toBe("true");
    expect(removeButton.attributes("data-search-index")).toBe("all");

    await removeButton.trigger("click");
    await flushPromises();

    expect(metadataClient.api.domain.removeAssetsFromDomain).toHaveBeenCalledWith(
      "Business.Sales",
      {
        assets: [
          expect.objectContaining({
            fullyQualifiedName: "service.database.orders",
            id: "asset-id",
            name: "orders",
            type: "table",
          }),
        ],
      }
    );
    expect(refresh).toHaveBeenCalledWith(true);
  });
});
