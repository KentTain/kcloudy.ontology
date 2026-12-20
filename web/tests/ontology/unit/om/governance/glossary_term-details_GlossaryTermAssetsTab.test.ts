import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";

import { metadataClient } from "@/ontology/api/om";
import GlossaryTermAssetsTab from "@/ontology/components/om/governance/glossary/term-details/GlossaryTermAssetsTab.vue";

const refresh = vi.fn(async () => undefined);

vi.mock("vue-sonner", () => ({ toast: { success: vi.fn() } }));

vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();
  return {
    ...actual,
    metadataClient: {
      api: {
        glossary: {
          removeAssetsFromGlossaryTerm: vi.fn(async () => ({})),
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
  props: { showRemoveAction: Boolean },
  setup(props, { emit, expose }) {
    expose({ refresh });
    return () =>
      h(
        "button",
        {
          "data-remove-enabled": String(props.showRemoveAction),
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

describe("GlossaryTermAssetsTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("removes the selected asset through the glossary-term relationship API", async () => {
    const wrapper = mount(GlossaryTermAssetsTab, {
      global: { stubs: { AssetManager: AssetManagerStub } },
      props: { termFqn: "Sales.Customer", termId: "term/id" },
    });

    await flushPromises();
    expect(wrapper.get('[data-testid="remove"]').attributes("data-remove-enabled")).toBe("true");

    await wrapper.get('[data-testid="remove"]').trigger("click");
    await flushPromises();

    expect(metadataClient.api.glossary.removeAssetsFromGlossaryTerm).toHaveBeenCalledWith(
      "term/id",
      [
        expect.objectContaining({
          fullyQualifiedName: "service.database.orders",
          id: "asset-id",
          name: "orders",
          type: "table",
        }),
      ]
    );
    expect(refresh).toHaveBeenCalledWith(true);
  });
});
