import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { ref } from "vue";

import { metadataClient } from "@/ontology/api/om";
import GlossaryTermOverviewTab from "@/ontology/components/om/governance/glossary/term-details/GlossaryTermOverviewTab.vue";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";

vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();
  return {
    ...actual,
    metadataClient: {
      api: {
        settings: {
          getGlossaryTermRelationSettings: vi.fn(async () => ({
            relationTypes: [{ category: "associative", displayName: "相关", name: "relatedTo" }],
          })),
        },
      },
    },
  };
});

describe("GlossaryTermOverviewTab", () => {
  it("loads relation settings and displays the configured relation name", async () => {
    const wrapper = mount(GlossaryTermOverviewTab, {
      global: {
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: {
          RouterLink: { template: "<a><slot /></a>" },
        },
      },
      props: {
        term: {
          fullyQualifiedName: "Sales.Customer",
          id: "term-id",
          name: "Customer",
          relatedTerms: [
            {
              relationType: "relatedTo",
              term: {
                fullyQualifiedName: "Sales.Account",
                id: "related-id",
                name: "Account",
                type: "glossaryTerm",
              },
            },
          ],
        },
      },
    });

    await flushPromises();

    expect(metadataClient.api.settings.getGlossaryTermRelationSettings).toHaveBeenCalledOnce();
    expect(wrapper.text()).toContain("相关");
    expect(wrapper.text()).not.toContain("relatedTo");
  });
});
