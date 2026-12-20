import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";

import { metadataClient } from "@/ontology/api/om";
import TopViewedEntitiesTable from "@/ontology/components/om/data-insights/TopViewedEntitiesTable.vue";

describe("TopViewedEntitiesTable", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("uses the explore asset detail route for entity names", async () => {
    const getAggregateChartData = vi
      .spyOn(metadataClient.api.dataInsights, "getAggregateChartData")
      .mockResolvedValue({
        data: [
          {
            entityFqn: "sample.ecommerce.orders",
            entityHref: "/wrong-route",
            entityType: "table",
            pageViews: 12,
          },
        ],
      });

    const wrapper = mount(TopViewedEntitiesTable, {
      global: {
        stubs: {
          RouterLink: {
            props: ["to"],
            template: '<a :data-to="to"><slot /></a>',
          },
        },
      },
      props: {
        filters: {
          dateRange: { end: "2026-08-13", start: "2026-08-07" },
          teams: [],
          tiers: [],
        },
        refreshKey: 0,
        timeRange: { end: 2, start: 1 },
      },
    });

    await flushPromises();

    const link = wrapper.get('a[data-to="/ontology/database-table/sample.ecommerce.orders"]');
    expect(link.text()).toBe("sample.ecommerce.orders");
    expect(wrapper.text()).not.toContain("每页条数");
    expect(getAggregateChartData).toHaveBeenCalledWith(
      expect.not.objectContaining({
        from: expect.anything(),
        size: expect.anything(),
      })
    );
  });
});
