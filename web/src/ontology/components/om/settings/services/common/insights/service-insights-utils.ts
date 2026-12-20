import {
  type DataInsightChartPoint,
  type DataInsightCustomChartResult,
  SystemChartType,
} from "@/ontology/api/om";

export const PLATFORM_INSIGHT_CHARTS = [
  { databaseOnly: false, label: "描述覆盖率", type: SystemChartType.DescriptionCoverage },
  { databaseOnly: false, label: "PII 覆盖率", type: SystemChartType.PIICoverage },
  { databaseOnly: false, label: "Tier 覆盖率", type: SystemChartType.TierCoverage },
  { databaseOnly: false, label: "Owner 覆盖率", type: SystemChartType.OwnersCoverage },
  { databaseOnly: true, label: "健康数据资产", type: SystemChartType.HealthyDataAssets },
] as const;

export interface PlatformInsightSummary {
  currentPercentage?: number;
  isIncreased: boolean;
  noRecords: boolean;
  numberOfDays: number;
  percentageChange?: number;
}

export function summarizePlatformInsight(
  result?: DataInsightCustomChartResult
): PlatformInsightSummary {
  const points = validChartPoints(result?.results);
  if (points.length === 0) {
    return {
      isIncreased: false,
      noRecords: true,
      numberOfDays: 0,
    };
  }

  const sortedPoints = [...points].sort((a, b) => a.day - b.day);
  const earliestPoint = sortedPoints[0];
  const currentPoint = sortedPoints.at(-1);
  if (!earliestPoint || !currentPoint) {
    return {
      isIncreased: false,
      noRecords: true,
      numberOfDays: 0,
    };
  }

  const hasSinglePoint = sortedPoints.length === 1;
  const earliestPercentage = hasSinglePoint ? 0 : earliestPoint.count;
  const currentPercentage = currentPoint.count;

  return {
    currentPercentage: roundToOneDecimal(currentPercentage),
    isIncreased: currentPercentage >= earliestPercentage,
    noRecords: false,
    numberOfDays: hasSinglePoint ? 1 : sortedPoints.length - 1,
    percentageChange: roundToOneDecimal(Math.abs(currentPercentage - earliestPercentage)),
  };
}

function validChartPoints(points: DataInsightChartPoint[] = []) {
  return points.filter((point) => Number.isFinite(point.day) && Number.isFinite(point.count));
}

function roundToOneDecimal(value: number) {
  return Math.round(value * 10) / 10;
}
