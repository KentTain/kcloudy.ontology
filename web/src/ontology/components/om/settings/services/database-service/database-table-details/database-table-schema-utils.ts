import type { TableColumn } from "@/ontology/api/om";

export type ColumnConstraintOptionValue = "NULL" | "NOT_NULL" | "UNIQUE" | "PRIMARY_KEY";

export interface ColumnConstraintOption {
  label: string;
  value: ColumnConstraintOptionValue;
}

export interface FlattenedTableColumn extends TableColumn {
  depth: number;
  expanded: boolean;
  hasChildren: boolean;
  parentPath?: string;
  path: string;
}

export function flattenTableColumns(
  columns?: TableColumn[],
  depth = 0,
  parentPath?: string
): FlattenedTableColumn[] {
  const result: FlattenedTableColumn[] = [];
  for (const column of columns ?? []) {
    const path = columnPath(column, parentPath);
    const children = flattenTableColumns(column.children, depth + 1, path);
    result.push({
      ...column,
      depth,
      expanded: Boolean(column.children?.length),
      hasChildren: Boolean(column.children?.length),
      parentPath,
      path,
    });
    result.push(...children);
  }
  return result;
}

export function countTableColumns(columns?: TableColumn[]): number {
  if (!columns?.length) {
    return 0;
  }
  return columns.reduce((total, column) => total + 1 + countTableColumns(column.children), 0);
}

export function columnPath(column: TableColumn, parentPath?: string) {
  const key = column.fullyQualifiedName || column.name || column.displayName || "column";
  return parentPath ? `${parentPath}.${key}` : key;
}

export function columnDisplayName(column: TableColumn) {
  return column.displayName || column.name || column.fullyQualifiedName || "-";
}

export function columnTypeLabel(column: TableColumn) {
  return column.dataTypeDisplay || column.dataType || "-";
}

export function columnConstraintLabel(constraint?: string) {
  if (!constraint) {
    return "-";
  }

  const normalized = constraint.trim().toUpperCase();
  return COLUMN_CONSTRAINT_LABELS[normalized] || constraint;
}

export function columnDescription(column: TableColumn) {
  return column.description?.trim() || "";
}

export const COLUMN_CONSTRAINT_OPTIONS: ColumnConstraintOption[] = [
  { label: "可空", value: "NULL" },
  { label: "非空", value: "NOT_NULL" },
  { label: "唯一", value: "UNIQUE" },
  { label: "主键", value: "PRIMARY_KEY" },
];

const COLUMN_CONSTRAINT_LABELS: Record<string, string> = {
  CLUSTER_KEY: "聚簇键",
  DIST_KEY: "分布键",
  FOREIGN_KEY: "外键",
  NOT_NULL: "非空",
  NULL: "可空",
  PRIMARY_KEY: "主键",
  SORT_KEY: "排序键",
  UNIQUE: "唯一",
};
