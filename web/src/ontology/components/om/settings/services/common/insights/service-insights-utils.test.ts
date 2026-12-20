import { describe, expect, it } from "vitest";

import { summarizePlatformInsight } from "./service-insights-utils";

describe("summarizePlatformInsight", () => {
  it("uses the earliest and latest day in the seven-day result", () => {
    expect(
      summarizePlatformInsight({
        results: [
          { count: 72.45, day: 3 },
          { count: 70.04, day: 1 },
          { count: 69.8, day: 2 },
        ],
      })
    ).toEqual({
      currentPercentage: 72.5,
      isIncreased: true,
      noRecords: false,
      numberOfDays: 2,
      percentageChange: 2.4,
    });
  });

  it("compares a single point with zero on the preceding day like OpenMetadata", () => {
    expect(
      summarizePlatformInsight({
        results: [{ count: 18.26, day: 1_700_000_000_000 }],
      })
    ).toEqual({
      currentPercentage: 18.3,
      isIncreased: true,
      noRecords: false,
      numberOfDays: 1,
      percentageChange: 18.3,
    });
  });

  it("keeps the change magnitude positive and reports its direction separately", () => {
    expect(
      summarizePlatformInsight({
        results: [
          { count: 81, day: 1 },
          { count: 75.5, day: 2 },
        ],
      })
    ).toMatchObject({
      currentPercentage: 75.5,
      isIncreased: false,
      percentageChange: 5.5,
    });
  });

  it("reports an empty result without inventing a percentage", () => {
    expect(summarizePlatformInsight({ results: [] })).toEqual({
      isIncreased: false,
      noRecords: true,
      numberOfDays: 0,
    });
  });
});
