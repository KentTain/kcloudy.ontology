import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { defineComponent, h } from "vue";

import DomainCustomPropertiesTab from "@/ontology/components/om/data-marketplace/domain/DomainCustomPropertiesTab.vue";

const EntityCustomPropertiesTabStub = defineComponent({
  name: "EntityCustomPropertiesTab",
  props: {
    entity: Object,
    entityType: String,
    hasEditAccess: Boolean,
    hasPermission: Boolean,
  },
  setup(props) {
    return () =>
      h("div", { "data-entity-type": props.entityType, "data-testid": "custom-properties" });
  },
});

describe("DomainCustomPropertiesTab", () => {
  it("reuses the shared custom-properties component for domain entities", () => {
    const domain = { extension: { criticality: "high" }, id: "domain-id", name: "Sales" };
    const wrapper = mount(DomainCustomPropertiesTab, {
      global: { stubs: { EntityCustomPropertiesTab: EntityCustomPropertiesTabStub } },
      props: { domain },
    });

    const customProperties = wrapper.getComponent(EntityCustomPropertiesTabStub);
    expect(customProperties.props("entityType")).toBe("domain");
    expect(customProperties.props("entity")).toEqual(domain);
    expect(customProperties.props("hasPermission")).toBe(true);
    expect(customProperties.props("hasEditAccess")).toBe(false);
  });
});
