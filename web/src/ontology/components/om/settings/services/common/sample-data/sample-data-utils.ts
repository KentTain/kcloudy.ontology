import type { TableSampleData } from "@/ontology/api/om";

export const SAMPLE_DATA_ROW_LIMIT_OPTIONS = [10, 25, 50, 100, 200];

export interface SampleDataColumn {
  dataType?: string;
  name: string;
}

export function normalizeSampleDataColumns(
  columns?: TableSampleData["columns"]
): SampleDataColumn[] {
  return (columns ?? []).map((column, index) => {
    if (typeof column === "string") {
      return { name: column };
    }
    return {
      dataType: column.dataType,
      name: column.name || `column_${index + 1}`,
    };
  });
}

export function sampleDataCellValue(value: unknown) {
  if (value === null || value === undefined || value === "") {
    return "";
  }
  if (typeof value === "string") {
    return value;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return JSON.stringify(value);
}

export function escapeCsvCell(value: string) {
  if (!/[",\n\r]/.test(value)) {
    return value;
  }
  return `"${value.replace(/"/g, '""')}"`;
}

export function buildSampleDataCsv(columns: SampleDataColumn[], rows: unknown[][]) {
  const header = columns.map((column) => escapeCsvCell(column.name)).join(",");
  const body = rows
    .map((row) =>
      columns.map((_column, index) => escapeCsvCell(sampleDataCellValue(row[index]))).join(",")
    )
    .join("\n");
  return [header, body].filter(Boolean).join("\n");
}
