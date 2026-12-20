import type {
  DataQualityDashboardFilters,
  DataQualityDimension,
  DataQualityReportRow,
  MetadataAsset,
  SearchOption,
  TagLabel,
  TestCase,
  TestDefinition,
  TestSummary,
} from "@/ontology/api/om";
import { INITIAL_TEST_SUMMARY } from "@/ontology/api/om";

export const DATA_QUALITY_TABS = [
  { label: "概要", value: "dashboard" },
  { label: "检查项", value: "test-cases" },
  { label: "检查组", value: "test-suites" },
  // T6：测试库（testDefinition 规则模板）迁入为第四 Tab，规则/检查项/结果一页
  { label: "质量规则", value: "test-definitions" },
] as const;

export const TEST_SUITE_SUB_TABS = [
  { label: "表检查组", value: "table-suites" },
  { label: "包检查组", value: "bundle-suites" },
] as const;

export type DataQualityTab = (typeof DATA_QUALITY_TABS)[number]["value"];
export type TestSuiteSubTab = (typeof TEST_SUITE_SUB_TABS)[number]["value"];

export const TEST_CASE_STATUS_OPTIONS = [
  { label: "Success", value: "Success" },
  { label: "Failed", value: "Failed" },
  { label: "Aborted", value: "Aborted" },
];

export const TEST_CASE_TYPE_OPTIONS = [
  { label: "表级测试", value: "Table" },
  { label: "列级测试", value: "Column" },
];

export const TEST_CASE_DIMENSION_OPTIONS: Array<{
  label: string;
  value: DataQualityDimension;
}> = [
  { label: "Accuracy", value: "Accuracy" },
  { label: "Completeness", value: "Completeness" },
  { label: "Consistency", value: "Consistency" },
  { label: "Integrity", value: "Integrity" },
  { label: "SQL", value: "SQL" },
  { label: "Uniqueness", value: "Uniqueness" },
  { label: "Validity", value: "Validity" },
  { label: "No Dimension", value: "NoDimension" },
];

export const DEFAULT_DIMENSIONS = TEST_CASE_DIMENSION_OPTIONS.map((option) => option.value);

export function getDefaultDateRange() {
  const end = new Date();
  end.setHours(23, 59, 59, 999);
  const start = new Date(end);
  start.setDate(start.getDate() - 6);
  start.setHours(0, 0, 0, 0);

  return {
    endDate: toDateInputValue(end),
    endTs: end.getTime(),
    startDate: toDateInputValue(start),
    startTs: start.getTime(),
  };
}

export function toDateInputValue(date: Date) {
  return date.toISOString().slice(0, 10);
}

export function dateInputToStartTs(value: string) {
  const date = new Date(value);
  date.setHours(0, 0, 0, 0);
  return date.getTime();
}

export function dateInputToEndTs(value: string) {
  const date = new Date(value);
  date.setHours(23, 59, 59, 999);
  return date.getTime();
}

export function entityDisplayName(entity?: {
  displayName?: string;
  fullyQualifiedName?: string;
  name?: string;
}) {
  return entity?.displayName || entity?.name || entity?.fullyQualifiedName || "--";
}

export function getOwnersText(owners?: Array<{ displayName?: string; name?: string }>) {
  return owners?.length ? owners.map(entityDisplayName).join(", ") : "--";
}

export function generateEntityLink(tableFqn: string, column?: string) {
  return column ? `<#E::table::${tableFqn}::columns::${column}>` : `<#E::table::${tableFqn}>`;
}

export function normalizeStatus(status?: string) {
  const value = String(status ?? "").toLowerCase();
  if (value === "success") {
    return "Success";
  }
  if (value === "failed") {
    return "Failed";
  }
  if (value === "aborted") {
    return "Aborted";
  }
  return status || "--";
}

export function statusClass(status?: string) {
  switch (normalizeStatus(status)) {
    case "Success":
      return "border-emerald-200 bg-emerald-50 text-emerald-700";
    case "Failed":
      return "border-red-200 bg-red-50 text-red-700";
    case "Aborted":
      return "border-amber-200 bg-amber-50 text-amber-700";
    default:
      return "border-border bg-muted text-muted-foreground";
  }
}

export function toNumber(value: unknown) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function getReportCount(row?: DataQualityReportRow, key?: string) {
  if (!row) {
    return 0;
  }
  if (key && row[key] !== undefined) {
    return toNumber(row[key]);
  }
  for (const fallbackKey of [
    "document_count",
    "entityWithTests",
    "count",
    "originEntityFQN",
    "fullyQualifiedName",
  ]) {
    if (row[fallbackKey] !== undefined) {
      return toNumber(row[fallbackKey]);
    }
  }
  return toNumber(row.document_count);
}

export function transformStatusRows(rows: DataQualityReportRow[] = []) {
  const summary = { aborted: 0, failed: 0, success: 0, total: 0 };
  for (const row of rows) {
    const status = normalizeStatus(
      String(row["testCaseResult.testCaseStatus"] ?? row.testCaseStatus ?? "")
    );
    const count = getReportCount(row);
    if (status === "Success") {
      summary.success += count;
    } else if (status === "Failed") {
      summary.failed += count;
    } else if (status === "Aborted") {
      summary.aborted += count;
    }
    summary.total += count;
  }
  return summary;
}

export function mergeSummary(partial: Partial<TestSummary>): TestSummary {
  return {
    ...INITIAL_TEST_SUMMARY,
    ...partial,
  };
}

export function successPercent(summary?: Partial<TestSummary>) {
  const total = summary?.total ?? 0;
  return total > 0 ? Math.round(((summary?.success ?? 0) / total) * 100) : 0;
}

export function optionFromAsset(asset: MetadataAsset): SearchOption {
  return {
    data: asset,
    label: asset.fullyQualifiedName || asset.displayName || asset.name,
    value: asset.fullyQualifiedName || asset.name,
  };
}

export function createTagsFromText(value: string, source: TagLabel["source"] = "Classification") {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean)
    .map(
      (item) =>
        ({
          source,
          tagFQN: item,
        }) satisfies TagLabel
    );
}

export function createParameterValues(
  params: Record<string, unknown>,
  definition?: TestDefinition
) {
  return Object.entries(params)
    .filter(([, value]) => {
      if (value === undefined || value === null || value === "") return false;
      if (Array.isArray(value)) {
        return value.some((item) => String(item ?? "").trim());
      }
      return true;
    })
    .map(([name, rawValue]) => {
      const paramDefinition = definition?.parameterDefinition?.find((param) => param.name === name);
      const normalizedArray = Array.isArray(rawValue)
        ? rawValue.map((item) => String(item ?? "").trim()).filter(Boolean)
        : undefined;
      const value =
        normalizedArray ||
        paramDefinition?.dataType === "ARRAY" ||
        paramDefinition?.dataType === "SET"
          ? JSON.stringify(
              normalizedArray ??
                String(rawValue)
                  .split(",")
                  .map((item) => item.trim())
                  .filter(Boolean)
            )
          : String(rawValue);

      return { name, value };
    });
}

export function generateTestName(input: {
  column?: string;
  tableName?: string;
  testDefinition?: TestDefinition;
  testLevel: string;
}) {
  const random = Math.random().toString(36).slice(2, 6);
  const testType = input.testDefinition?.name ?? "test";
  const prefix = input.testLevel === "TABLE" ? input.tableName : input.column;
  const raw = `${prefix || "entity"}_${testType}_${random}`;
  const normalized = raw
    .replace(/([a-z])([A-Z])/g, "$1_$2")
    .replace(/[^a-zA-Z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .toLowerCase();

  return normalized.length > 256 ? `${testType}_${random}`.toLowerCase() : normalized;
}

export function buildDashboardMustFilters(
  filters: DataQualityDashboardFilters = {},
  options: {
    isResultIndex?: boolean;
    isTableIndex?: boolean;
    unhealthy?: boolean;
  } = {}
) {
  const must: unknown[] = [];
  const testCasePrefix = options.isResultIndex ? "testCase." : "";

  if (options.unhealthy) {
    must.push({
      terms: {
        "testCaseStatus.keyword": ["Failed", "Aborted"],
      },
    });
  }
  if (filters.ownerFqn) {
    const path = `${testCasePrefix}owners`;
    must.push({
      nested: {
        path,
        query: { term: { [`${path}.name`]: filters.ownerFqn } },
      },
    });
  }
  const governedTerms = [...new Set([...(filters.tags ?? []), ...(filters.glossaryTerms ?? [])])];
  if (governedTerms.length) {
    if (options.isTableIndex) {
      must.push({
        bool: {
          minimum_should_match: 1,
          should: governedTerms.map((tag) => ({ term: { "tags.tagFQN": tag } })),
        },
      });
    } else {
      const path = `${testCasePrefix}tags`;
      must.push({
        nested: {
          path,
          query: {
            bool: {
              should: governedTerms.map((tag) => ({
                match: { [`${path}.tagFQN`]: tag },
              })),
            },
          },
        },
      });
    }
  }
  if (filters.tier?.length) {
    must.push({
      bool: {
        minimum_should_match: 1,
        should: filters.tier.map((tier) => ({
          term: { [`${testCasePrefix}tier.tagFQN`]: tier },
        })),
      },
    });
  }
  if (filters.certification?.length) {
    must.push({
      bool: {
        minimum_should_match: 1,
        should: filters.certification.flatMap((certification): unknown[] => {
          if (options.isTableIndex) {
            return [
              {
                term: {
                  "certification.tagLabel.tagFQN": certification,
                },
              },
              { term: { "certification.tagFQN": certification } },
            ];
          }

          return [
            {
              term: {
                [`${testCasePrefix}certification.tagFQN`]: certification,
              },
            },
            {
              term: {
                [`${testCasePrefix}certification.tagLabel.tagFQN`]: certification,
              },
            },
          ];
        }),
      },
    });
  }
  if (filters.dataProductFqns?.length) {
    must.push({
      bool: {
        minimum_should_match: 1,
        should: filters.dataProductFqns.map((fqn) => ({
          term: { [`${testCasePrefix}dataProducts.fullyQualifiedName`]: fqn },
        })),
      },
    });
  }
  if (filters.entityFQN) {
    must.push({
      term: {
        [options.isTableIndex ? "fullyQualifiedName.keyword" : "originEntityFQN"]:
          filters.entityFQN,
      },
    });
  }
  if (filters.serviceName) {
    must.push({ term: { "service.name.keyword": filters.serviceName } });
  }
  if (filters.testPlatforms?.length) {
    must.push({ terms: { testPlatforms: filters.testPlatforms } });
  }
  if (filters.dataQualityDimension) {
    must.push({ term: { dataQualityDimension: filters.dataQualityDimension } });
  }
  if (filters.testCaseStatus) {
    must.push({
      term: { "testCaseResult.testCaseStatus": filters.testCaseStatus },
    });
  }
  if (filters.testCaseType) {
    must.push({ term: { testCaseType: filters.testCaseType } });
  }
  if ((filters.startTs || filters.endTs) && !options.isTableIndex) {
    const timestampField = options.isResultIndex ? "timestamp" : "testCaseResult.timestamp";
    must.push({
      range: {
        [timestampField]: {
          gte: filters.startTs,
          lte: filters.endTs,
        },
      },
    });
  }
  if (!options.isResultIndex) {
    must.push({
      term: {
        deleted: false,
      },
    });
  }

  return must;
}

export function buildReportQuery(must: unknown[], mustNot: unknown[] = []) {
  return JSON.stringify({
    query: {
      bool: {
        must,
        ...(mustNot.length ? { must_not: mustNot } : {}),
      },
    },
  });
}

export function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

export function testCaseEntityName(testCase: TestCase) {
  const entityLink = testCase.entityLink ?? testCase.entityFQN ?? "";
  const match = entityLink.match(/<#E::table::([^>]+)>/);
  return match?.[1]?.replace(/::columns::/g, ".") ?? testCase.entityFQN ?? "--";
}
