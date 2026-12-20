import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";

import { metadataClient } from "@/ontology/api/om";
import type { AssetRecord } from "@/ontology/components/om/asset-manager/asset-manager-types";
import TagAssetsTab from "@/ontology/components/om/governance/tag-details/TagAssetsTab.vue";

vi.mock("@/ontology/api/om", () => ({
  metadataClient: {
    api: {
      categories: {
        removeAssetsFromTag: vi.fn(async () => ({})),
      },
      search: {
        query: vi.fn(async () => ({
          aggregations: {},
        })),
      },
    },
  },
}));

vi.mock("vue-sonner", () => ({
  toast: {
    error: vi.fn(),
    success: vi.fn(),
  },
}));

const assetManagerRefresh = vi.fn();
const asset: AssetRecord = {
  entityType: "table",
  fullyQualifiedName: "service.database.orders",
  glossaryTerms: [],
  id: "asset-id",
  name: "orders",
  owners: [],
  raw: {
    entityType: "table",
    name: "orders",
  },
  tags: [],
};

const AssetManagerStub = defineComponent({
  emits: ["error", "filter-query-change", "loaded", "query-change", "remove", "update:filterValue"],
  name: "AssetManager",
  setup(_, { emit, expose }) {
    expose({
      refresh: assetManagerRefresh,
    });

    return () =>
      h("div", [
        h(
          "button",
          {
            "data-testid": "loaded",
            onClick: () => emit("loaded", [], 11),
            type: "button",
          },
          "loaded"
        ),
        h(
          "button",
          {
            "data-testid": "remove",
            onClick: () => emit("remove", asset),
            type: "button",
          },
          "remove"
        ),
      ]);
  },
});

describe("TagAssetsTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("keeps the existing tab count stable when mounted and emits total after load", async () => {
    const wrapper = mount(TagAssetsTab, {
      global: {
        stubs: {
          AssetManager: AssetManagerStub,
        },
      },
      props: {
        tagFqn: "BusinessDomain.BOMManagement",
      },
    });

    await flushPromises();

    expect(metadataClient.api.search.query).toHaveBeenCalledTimes(1);
    expect(wrapper.emitted("assetCountChange")).toBeUndefined();

    await wrapper.get('[data-testid="loaded"]').trigger("click");

    expect(wrapper.emitted("assetCountChange")?.[0]?.[0]).toBe(11);
  });

  it("removes only the tag relationship and refreshes the asset list", async () => {
    const wrapper = mount(TagAssetsTab, {
      global: {
        stubs: {
          AssetManager: AssetManagerStub,
        },
      },
      props: {
        tagFqn: "BusinessDomain.BOMManagement",
        tagId: "tag-id",
      },
    });

    await flushPromises();
    await wrapper.get('[data-testid="remove"]').trigger("click");
    await flushPromises();

    expect(metadataClient.api.categories.removeAssetsFromTag).toHaveBeenCalledWith("tag-id", [
      expect.objectContaining({
        fullyQualifiedName: asset.fullyQualifiedName,
        id: asset.id,
        type: asset.entityType,
      }),
    ]);
    expect(assetManagerRefresh).toHaveBeenCalledWith(true);
  });

  it("refreshes the asset list when the parent changes the refresh key", async () => {
    const wrapper = mount(TagAssetsTab, {
      global: {
        stubs: {
          AssetManager: AssetManagerStub,
        },
      },
      props: {
        refreshKey: 0,
        tagFqn: "BusinessDomain.BOMManagement",
      },
    });

    await flushPromises();
    assetManagerRefresh.mockClear();

    await wrapper.setProps({ refreshKey: 1 });
    await flushPromises();

    expect(assetManagerRefresh).toHaveBeenCalledWith(true);
  });
});
