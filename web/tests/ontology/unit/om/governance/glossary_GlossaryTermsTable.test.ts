import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";

import { type Glossary, type GlossaryTerm, metadataClient } from "@/ontology/api/om";
import GlossaryTermsTable from "@/ontology/components/om/governance/glossary/GlossaryTermsTable.vue";

vi.mock("vue-sonner", () => ({ toast: { error: vi.fn() } }));
vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();
  return {
    ...actual,
    metadataClient: {
      api: {
        glossary: {
          listGlossaryTerms: vi.fn(),
          searchGlossaryTerms: vi.fn(),
        },
      },
    },
  };
});

const RouterLinkStub = defineComponent({
  name: "RouterLink",
  props: { to: { required: true, type: [String, Object] } },
  setup(props, { slots }) {
    return () => h("a", { "data-to": String(props.to) }, slots.default?.());
  },
});

const glossary: Glossary = { fullyQualifiedName: "Sales", id: "glossary-id", name: "Sales" };
const rootTerm: GlossaryTerm = {
  childrenCount: 1,
  entityStatus: "Approved",
  fullyQualifiedName: "Sales.Customer",
  id: "root-id",
  name: "Customer",
};

describe("GlossaryTermsTable term scope", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(metadataClient.api.glossary.listGlossaryTerms).mockResolvedValue({
      data: [
        { childrenCount: 0, fullyQualifiedName: "Sales.Customer.VIP", id: "vip-id", name: "VIP" },
      ],
      page: 1,
      page_size: 50,
      paging: {},
      total: 1,
    });
    vi.mocked(metadataClient.api.glossary.searchGlossaryTerms).mockResolvedValue({
      data: [],
      page: 1,
      page_size: 50,
      total: 0,
    });
  });

  it("loads direct children from the current term and navigates by name", async () => {
    const wrapper = mount(GlossaryTermsTable, {
      global: { stubs: { RouterLink: RouterLinkStub } },
      props: { glossary, rootTerm },
    });
    await flushPromises();

    expect(metadataClient.api.glossary.listGlossaryTerms).toHaveBeenCalledWith(
      expect.objectContaining({ directChildrenOf: "Sales.Customer" })
    );
    expect(wrapper.get("a[data-to]").attributes("data-to")).toBe(
      "/ontology/governance/glossary/Sales.Customer.VIP"
    );
    expect(wrapper.text()).toContain("VIP");
  });

  it("clips the scroll viewport to the table border radius", async () => {
    const wrapper = mount(GlossaryTermsTable, {
      global: { stubs: { RouterLink: RouterLinkStub } },
      props: { glossary, rootTerm },
    });
    await flushPromises();

    const frame = wrapper.get(".relative.overflow-hidden.rounded-md");
    const viewport = frame.get(":scope > .overflow-auto");
    expect(viewport.classes()).toContain("rounded-[inherit]");
    expect(wrapper.get("thead").classes()).toContain("bg-background");
    expect(wrapper.get("thead").classes()).not.toContain("backdrop-blur");
    expect(frame.get(':scope > [aria-hidden="true"]').classes()).toEqual(
      expect.arrayContaining([
        "pointer-events-none",
        "absolute",
        "inset-0",
        "z-30",
        "rounded-[inherit]",
        "border",
      ])
    );
  });

  it("adds a direct child locally without refreshing the tree", async () => {
    const wrapper = mount(GlossaryTermsTable, {
      global: { stubs: { RouterLink: RouterLinkStub } },
      props: { glossary, rootTerm },
    });
    await flushPromises();
    vi.mocked(metadataClient.api.glossary.listGlossaryTerms).mockClear();

    await (
      wrapper.vm as unknown as {
        applyChildTermSaved: (parent: GlossaryTerm, child: GlossaryTerm) => Promise<void>;
      }
    ).applyChildTermSaved(rootTerm, {
      fullyQualifiedName: "Sales.Customer.Standard",
      id: "standard-id",
      name: "Standard",
    });
    await flushPromises();

    expect(wrapper.text()).toContain("Standard");
    expect(metadataClient.api.glossary.listGlossaryTerms).not.toHaveBeenCalled();
    expect(wrapper.emitted("rootCountChange")?.at(-1)?.[0]).toBe(2);
  });
});
