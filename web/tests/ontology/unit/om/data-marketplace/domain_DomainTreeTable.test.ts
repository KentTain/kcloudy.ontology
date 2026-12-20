import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { metadataClient } from "@/ontology/api/om";
import DomainTreeTable from "@/ontology/components/om/data-marketplace/domain/DomainTreeTable.vue";

vi.mock("vue-sonner", () => ({ toast: { error: vi.fn() } }));
vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();
  return {
    ...actual,
    metadataClient: {
      api: {
        domain: {
          listDomainHierarchy: vi.fn(),
          searchDomains: vi.fn(),
        },
      },
    },
  };
});

describe("DomainTreeTable", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(metadataClient.api.domain.searchDomains).mockResolvedValue({
      aggregations: {
        "domainType.keyword": {
          buckets: [{ doc_count: 1, key: "Aggregate" }],
        },
      },
      items: [],
      page: 1,
      size: 10,
      total: 0,
    });
  });

  it("loads filtered root domains and exposes list aggregations", async () => {
    const filterQuery = {
      query: {
        bool: {
          must: [{ bool: { should: [{ term: { "domainType.keyword": "Aggregate" } }] } }],
        },
      },
    };
    const wrapper = mount(DomainTreeTable, {
      global: {
        stubs: {
          DataTable: true,
          RouterLink: true,
        },
      },
      props: {
        filterQuery,
        searchKeyword: "sales",
      },
    });

    await flushPromises();

    expect(metadataClient.api.domain.searchDomains).toHaveBeenCalledTimes(1);
    const params = vi.mocked(metadataClient.api.domain.searchDomains).mock.calls[0]?.[0];
    expect(params).toMatchObject({ page: 1, query: "sales", size: 10 });
    expect(JSON.stringify(params?.queryFilter)).toContain('"field":"parent"');
    expect(JSON.stringify(params?.queryFilter)).toContain('"domainType.keyword":"Aggregate"');
    expect(wrapper.emitted("aggregationsChange")?.[0]?.[0]).toEqual({
      "domainType.keyword": {
        buckets: [{ doc_count: 1, key: "Aggregate" }],
      },
    });
  });
});
