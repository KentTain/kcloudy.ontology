import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";

import { metadataClient } from "@/ontology/api/om";
import GlossaryTermDetailPanel from "@/ontology/components/om/governance/glossary/term-details/GlossaryTermDetailPanel.vue";

const routerReplace = vi.fn();
const termDialogOpenCreate = vi.fn();

vi.mock("vue-router", () => ({
  useRoute: () => ({ query: {} }),
  useRouter: () => ({ replace: routerReplace }),
}));

vi.mock("vue-sonner", () => ({ toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn() } }));

vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();
  return {
    ...actual,
    metadataClient: {
      api: {
        feed: {
          getActivityCount: vi.fn(async () => ({ totalCount: 7 })),
        },
        glossary: {
          addAssetsToGlossaryTerm: vi.fn(async () => ({})),
          getGlossaryByName: vi.fn(async () => ({
            fullyQualifiedName: "Sales",
            id: "glossary-id",
            name: "Sales",
          })),
          getGlossaryTermByFqn: vi.fn(async () => ({
            childrenCount: 3,
            fullyQualifiedName: "Sales.Customer",
            glossary: {
              fullyQualifiedName: "Sales",
              id: "glossary-id",
              name: "Sales",
              type: "glossary",
            },
            id: "term-id",
            name: "Customer",
          })),
        },
        search: {
          query: vi.fn(async () => ({ hits: { hits: [], total: { value: 11 } } })),
        },
      },
    },
  };
});

vi.mock("@/ontology/composables/useAppBreadcrumbs", () => ({ useAppBreadcrumbs: vi.fn() }));
vi.mock("@/ontology/composables/useMessageBox", () => ({
  useMessageBox: () => ({ value: undefined }),
}));
vi.mock("@/ontology/stores/metadata-user.store", () => ({
  useMetadataUserStore: () => ({ user: { id: "user-id" } }),
}));

const DetailTabsStub = defineComponent({
  name: "GlossaryTermDetailTabs",
  props: { assetCount: Number, childrenCount: Number, feedCount: Number, modelValue: String },
  setup(props, { slots }) {
    return () =>
      h("div", [
        h(
          "span",
          { "data-testid": "counts" },
          `${props.childrenCount}/${props.assetCount}/${props.feedCount}`
        ),
        slots.overview?.(),
        slots.glossary_terms?.(),
        slots.assets?.(),
        slots.activity_feed?.(),
        slots.relations_graph?.(),
        slots.custom_properties?.(),
        slots.data_observability?.(),
      ]);
  },
});

const ActivityStub = defineComponent({
  name: "EntityActivityFeedTab",
  props: { entityFqn: String, entityType: String },
  setup(props) {
    return () =>
      h("div", {
        "data-fqn": props.entityFqn,
        "data-testid": "activity",
        "data-type": props.entityType,
      });
  },
});

const RelationStub = defineComponent({
  name: "GlossaryTermRelationGraphTab",
  props: { glossaryId: String, termId: String },
  setup(props) {
    return () =>
      h("div", {
        "data-glossary": props.glossaryId,
        "data-term": props.termId,
        "data-testid": "graph",
      });
  },
});

const DetailHeaderActionsStub = defineComponent({
  emits: ["add-asset", "add-term"],
  name: "GlossaryTermDetailHeader",
  setup(_, { emit }) {
    return () =>
      h("div", [
        h("button", { "data-testid": "add-term", onClick: () => emit("add-term") }, "新增术语"),
        h("button", { "data-testid": "add-asset", onClick: () => emit("add-asset") }, "添加资产"),
      ]);
  },
});

const TermDialogStub = defineComponent({
  name: "GlossaryTermFormDialog",
  setup(_, { expose }) {
    expose({ openCreateDialog: termDialogOpenCreate });
    return () => h("div");
  },
});

const AssetSelectionModalStub = defineComponent({
  emits: ["submit", "update:open"],
  name: "AssetSelectionModal",
  props: { excludedEntityTypes: Array, excludeTagFqn: String, open: Boolean, searchIndex: String },
  setup(props, { emit }) {
    return () =>
      props.open
        ? h(
            "button",
            {
              "data-testid": "submit-assets",
              onClick: () =>
                emit("submit", [
                  {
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
            "提交资产"
          )
        : h("div");
  },
});

describe("GlossaryTermDetailPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("loads the current term and wires counts and entity scopes", async () => {
    const wrapper = mount(GlossaryTermDetailPanel, {
      global: {
        stubs: {
          EntityActivityFeedTab: ActivityStub,
          GlossaryTermAssetsTab: true,
          GlossaryTermChildrenTab: true,
          GlossaryTermCustomPropertiesTab: true,
          GlossaryTermDataObservabilityTab: true,
          GlossaryTermDetailHeader: true,
          GlossaryTermDetailTabs: DetailTabsStub,
          GlossaryTermFormDialog: true,
          GlossaryTermOverviewTab: true,
          GlossaryTermRelationGraphTab: RelationStub,
          RouterLink: true,
        },
      },
      props: { fqn: "Sales.Customer", tab: "overview" },
    });

    await flushPromises();

    expect(metadataClient.api.glossary.getGlossaryTermByFqn).toHaveBeenCalledWith(
      "Sales.Customer",
      expect.objectContaining({ signal: expect.any(AbortSignal) })
    );
    expect(wrapper.get('[data-testid="counts"]').text()).toBe("3/11/7");
    expect(wrapper.get('[data-testid="activity"]').attributes()).toMatchObject({
      "data-fqn": "Sales.Customer",
      "data-type": "glossaryTerm",
    });
    expect(wrapper.get('[data-testid="graph"]').attributes()).toMatchObject({
      "data-glossary": "glossary-id",
      "data-term": "term-id",
    });
    expect(JSON.stringify(vi.mocked(metadataClient.api.search.query).mock.calls[0]?.[0])).toContain(
      "tags.tagFQN"
    );
  });

  it("wires header actions to child creation and glossary asset assignment", async () => {
    const wrapper = mount(GlossaryTermDetailPanel, {
      global: {
        stubs: {
          AssetSelectionModal: AssetSelectionModalStub,
          EntityActivityFeedTab: ActivityStub,
          GlossaryTermAssetsTab: true,
          GlossaryTermChildrenTab: true,
          GlossaryTermCustomPropertiesTab: true,
          GlossaryTermDataObservabilityTab: true,
          GlossaryTermDetailHeader: DetailHeaderActionsStub,
          GlossaryTermDetailTabs: DetailTabsStub,
          GlossaryTermFormDialog: TermDialogStub,
          GlossaryTermOverviewTab: true,
          GlossaryTermRelationGraphTab: RelationStub,
          RouterLink: true,
        },
      },
      props: { fqn: "Sales.Customer", tab: "overview" },
    });

    await flushPromises();
    const assetSelection = wrapper.findComponent(AssetSelectionModalStub);
    expect(assetSelection.props("searchIndex")).toBe("dataAsset");
    expect(assetSelection.props("excludedEntityTypes")).toEqual([
      "glossaryTerm",
      "tag",
      "dataProduct",
    ]);
    expect(assetSelection.props("excludeTagFqn")).toBe("Sales.Customer");

    await wrapper.get('[data-testid="add-term"]').trigger("click");

    expect(termDialogOpenCreate).toHaveBeenCalledWith(expect.objectContaining({ id: "term-id" }));

    await wrapper.get('[data-testid="add-asset"]').trigger("click");
    await wrapper.get('[data-testid="submit-assets"]').trigger("click");
    await flushPromises();

    expect(metadataClient.api.glossary.addAssetsToGlossaryTerm).toHaveBeenCalledWith("term-id", [
      expect.objectContaining({
        fullyQualifiedName: "service.database.orders",
        id: "asset-id",
        name: "orders",
        type: "table",
      }),
    ]);
  });
});
