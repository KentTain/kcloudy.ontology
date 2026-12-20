import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { nextTick } from "vue";

import GlossaryTermDetailHeader from "@/ontology/components/om/governance/glossary/term-details/GlossaryTermDetailHeader.vue";

afterEach(() => {
  document.body.innerHTML = "";
});

describe("GlossaryTermDetailHeader", () => {
  it("opens the more menu and exposes term and asset actions", async () => {
    const wrapper = mount(GlossaryTermDetailHeader, {
      attachTo: document.body,
      props: {
        permissions: {
          Create: true,
          Delete: true,
          EditAll: true,
          ViewAll: true,
          ViewBasic: true,
          ViewCustomFields: true,
        },
        term: {
          entityStatus: "Approved",
          fullyQualifiedName: "Sales.Customer",
          id: "term-id",
          name: "Customer",
        },
      },
    });

    await wrapper.get('button[aria-label="更多操作"]').trigger("click");
    await nextTick();

    expect(document.body.textContent).toContain("新增术语");
    expect(document.body.textContent).toContain("添加资产");
    expect(document.body.textContent).toContain("删除术语");
  });
});
