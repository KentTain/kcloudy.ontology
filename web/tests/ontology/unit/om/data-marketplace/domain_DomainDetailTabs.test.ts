import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import DomainDetailTabs from "@/ontology/components/om/data-marketplace/domain/DomainDetailTabs.vue";

describe("DomainDetailTabs", () => {
  it("matches the glossary detail tabs layout and displays available counts", () => {
    const wrapper = mount(DomainDetailTabs, {
      props: {
        assetCount: 12,
        childrenCount: 3,
        dataProductCount: 7,
        modelValue: "overview",
      },
      slots: {
        overview: "概览内容",
      },
    });

    const tabs = wrapper.findAll('[role="tab"]');
    expect(tabs.map((tab) => tab.text())).toEqual([
      "概览",
      "资产 12",
      "子域 3",
      "数据产品 7",
      "活动信息流",
      "自定义属性",
    ]);
    expect(wrapper.find('[role="tablist"] svg').exists()).toBe(false);
    expect(wrapper.text()).toContain("概览内容");
  });
});
