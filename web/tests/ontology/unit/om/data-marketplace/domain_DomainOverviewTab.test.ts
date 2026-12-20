import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import DomainOverviewTab from "@/ontology/components/om/data-marketplace/domain/DomainOverviewTab.vue";

describe("DomainOverviewTab", () => {
  it("renders all domain metadata in one basic-information module", () => {
    const wrapper = mount(DomainOverviewTab, {
      props: {
        domain: {
          description: "<p>销售业务域</p>",
          displayName: "销售域",
          domainType: "Consumer-aligned",
          experts: [{ displayName: "业务专家", id: "expert-id" }],
          fullyQualifiedName: "Business.Sales",
          owners: [{ displayName: "负责人", id: "owner-id" }],
          tags: [
            { source: "Classification", tagFQN: "PII.Sensitive" },
            { source: "Glossary", tagFQN: "Business.Customer" },
          ],
        },
      },
    });

    expect(wrapper.findAll("h2")).toHaveLength(1);
    expect(wrapper.get("h2").text()).toBe("基础信息");
    expect(wrapper.text()).toContain("销售业务域");
    expect(wrapper.text()).toContain("负责人");
    expect(wrapper.text()).toContain("业务专家");
    expect(wrapper.text()).toContain("消费者对齐");
    expect(wrapper.text()).toContain("Business.Customer");
  });
});
