import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";

import { metadataClient } from "@/ontology/api/om";
import TagDetailPage from "@/ontology/components/om/governance/tag-details/TagDetailPage.vue";

const routerReplace = vi.fn();

vi.mock("vue-router", () => ({
  useRoute: () => ({ query: {} }),
  useRouter: () => ({ replace: routerReplace }),
}));

vi.mock("vue-sonner", () => ({
  toast: {
    error: vi.fn(),
    success: vi.fn(),
    warning: vi.fn(),
  },
}));

vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();

  return {
    ...actual,
    metadataClient: {
      api: {
        categories: {
          getClassificationByName: vi.fn(async () => ({
            fullyQualifiedName: "BusinessDomain",
            name: "BusinessDomain",
          })),
          getTagByFqn: vi.fn(async () => ({
            classification: {
              fullyQualifiedName: "BusinessDomain",
              name: "BusinessDomain",
            },
            fullyQualifiedName: "BusinessDomain.BOMManagement",
            id: "tag-id",
            name: "BOMManagement",
          })),
        },
        feed: {
          getActivityCount: vi.fn(async () => ({
            totalCount: 0,
          })),
        },
        search: {
          query: vi.fn(async () => ({
            hits: {
              hits: [],
              total: {
                value: 11,
              },
            },
          })),
        },
      },
    },
  };
});

vi.mock("@/ontology/composables/useAppBreadcrumbs", () => ({
  useAppBreadcrumbs: vi.fn(),
}));

vi.mock("@/ontology/composables/useMessageBox", () => ({
  useMessageBox: () => ({ value: undefined }),
}));

vi.mock("@/ontology/stores/metadata-user.store", () => ({
  useMetadataUserStore: () => ({
    user: {
      id: "user-id",
    },
  }),
}));

const ServiceDetailShellStub = defineComponent({
  name: "ServiceDetailShell",
  setup(_, { slots }) {
    return () => h("div", [slots.header?.(), slots.default?.()]);
  },
});

const TagDetailTabsStub = defineComponent({
  name: "TagDetailTabs",
  props: {
    assetCount: Number,
    feedCount: Number,
    modelValue: String,
  },
  setup(props) {
    return () => h("div", { "data-testid": "asset-count" }, String(props.assetCount));
  },
});

describe("TagDetailPage", () => {
  it("loads asset count before switching to the assets tab", async () => {
    const wrapper = mount(TagDetailPage, {
      global: {
        stubs: {
          RouterLink: true,
          ServiceDetailShell: ServiceDetailShellStub,
          TagAssetsTab: true,
          TagDataObservabilityTab: true,
          TagDetailHeader: true,
          TagDetailTabs: TagDetailTabsStub,
          TagFormDialog: true,
          TagOverviewTab: true,
        },
      },
      props: {
        fqn: "BusinessDomain.BOMManagement",
        tab: "overview",
      },
    });

    await flushPromises();

    expect(metadataClient.api.search.query).toHaveBeenCalledWith(
      expect.objectContaining({
        fetchSource: false,
        index: "all",
        query: "",
        size: 0,
        trackTotalHits: true,
      })
    );
    expect(JSON.stringify(vi.mocked(metadataClient.api.search.query).mock.calls[0]?.[0])).toContain(
      "tags.tagFQN"
    );
    expect(wrapper.get('[data-testid="asset-count"]').text()).toBe("11");
  });
});
