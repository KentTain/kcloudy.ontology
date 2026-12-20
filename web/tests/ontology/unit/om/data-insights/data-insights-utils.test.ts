import { describe, expect, it } from "vitest";

import { DataInsightChart, type Kpi, KpiTargetType } from "@/ontology/api/om";
import {
  createKpiPatch,
  formatDuration,
  getAvailableKpiChartTypes,
  getDataInsightChartForKpi,
  summarizeSeries,
} from "@/ontology/components/om/data-insights/data-insights-utils";

describe("data-insights-utils", () => {
  it("maps KPI chart and metric type to OpenMetadata chart names", () => {
    expect(getDataInsightChartForKpi("description", KpiTargetType.Percentage)).toBe(
      DataInsightChart.PercentageOfDataAssetWithDescriptionKpi
    );
    expect(getDataInsightChartForKpi("owner", KpiTargetType.Number)).toBe(
      DataInsightChart.NumberOfDataAssetWithOwnerKpi
    );
  });

  it("filters KPI chart types that already exist", () => {
    const kpis: Kpi[] = [
      {
        dataInsightChart: {
          fullyQualifiedName: DataInsightChart.PercentageOfDataAssetWithDescriptionKpi,
        },
        id: "1",
        name: "description-kpi",
      },
    ];

    expect(getAvailableKpiChartTypes(kpis)).toEqual(["owner", "totalAssets", "glossaryTerms"]);
  });

  it("creates minimal JSON patch operations for editable KPI fields", () => {
    const patch = createKpiPatch(
      {
        description: "old",
        displayName: "Old",
        endDate: 3,
        id: "1",
        name: "kpi",
        startDate: 1,
        targetValue: 80,
      },
      {
        description: "new",
        displayName: "Old",
        endDate: 3,
        startDate: 2,
        targetValue: 90,
      }
    );

    expect(patch).toEqual([
      { op: "replace", path: "/description", value: "new" },
      { op: "replace", path: "/targetValue", value: 90 },
      { op: "replace", path: "/startDate", value: 2 },
    ]);
  });

  it("formats session duration in seconds", () => {
    expect(formatDuration(45)).toBe("45 秒");
    expect(formatDuration(125)).toBe("2 分 5 秒");
  });

  it("summarizes grouped number series by timestamp totals", () => {
    expect(
      summarizeSeries([
        {
          name: "table",
          points: [
            { label: "1", ts: 1, value: 10 },
            { label: "2", ts: 2, value: 12 },
          ],
        },
        {
          name: "dashboard",
          points: [
            { label: "1", ts: 1, value: 5 },
            { label: "2", ts: 2, value: 7 },
          ],
        },
      ])
    ).toEqual({
      change: 4,
      latest: 19,
    });
  });
});
