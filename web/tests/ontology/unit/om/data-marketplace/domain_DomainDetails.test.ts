import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { defineComponent, nextTick } from "vue";

import { metadataClient } from "@/ontology/api/om";
import DomainDetails from "@/ontology/components/om/data-marketplace/domain/DomainDetails.vue";

vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();
  return {
    ...actual,
    metadataClient: {
      api: {
        domain: {
          listDomainHierarchy: vi.fn(async () => ({ items: [], page: 1, size: 1, total: 3 })),
        },
        search: {
          query: vi.fn(async ({ index }: { index: string }) => ({
            hits: { hits: [], total: { value: index === "dataProduct" ? 7 : 12 } },
          })),
        },
      },
    },
  };
});

const EmptyStub = defineComponent({ name: "EmptyStub", template: "<div />" });

afterEach(() => {
  document.body.innerHTML = "";
});

describe("DomainDetails", () => {
  it("keeps edit outside the more menu and omits the header description", async () => {
    const wrapper = mount(DomainDetails, {
      attachTo: document.body,
      global: {
        stubs: {
          DomainActivityFeed: EmptyStub,
          DomainAssetsTab: EmptyStub,
          DomainCustomPropertiesTab: EmptyStub,
          DomainDataProductsTab: EmptyStub,
          DomainOverviewTab: EmptyStub,
          DomainSubDomainsTab: EmptyStub,
        },
      },
      props: {
        domain: {
          description: "这段描述只应出现在概览中",
          displayName: "销售域",
          fullyQualifiedName: "Business.Sales",
          id: "domain-id",
          name: "Sales",
        },
      },
    });

    const header = wrapper.get("section > div");
    expect(header.text()).toContain("编辑");
    expect(header.text()).not.toContain("这段描述只应出现在概览中");

    await flushPromises();
    expect(wrapper.findAll('[role="tab"]').map((tab) => tab.text())).toEqual([
      "概览",
      "资产 12",
      "子域 3",
      "数据产品 7",
      "活动信息流",
      "自定义属性",
    ]);
    expect(metadataClient.api.search.query).toHaveBeenCalledTimes(2);
    expect(metadataClient.api.domain.listDomainHierarchy).toHaveBeenCalledWith({
      directChildrenOf: "Business.Sales",
      limit: 1,
      page: 1,
    });

    await wrapper.get('button[aria-label="更多操作"]').trigger("click");
    await nextTick();

    expect(document.body.textContent).toContain("添加资产");
    expect(document.body.textContent).toContain("添加子域");
    expect(document.body.textContent).toContain("添加数据产品");
    expect(document.body.textContent).toContain("删除域");
  });
});
