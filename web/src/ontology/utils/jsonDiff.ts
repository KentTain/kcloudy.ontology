/**
 * JSON 深度差异（版本对比页三色标注数据源）
 */

export type DiffStatus = "added" | "removed" | "changed" | "unchanged";

export interface DiffNode {
  key: string;
  /** 点分隔路径（如 votes.upVotes） */
  path: string;
  status: DiffStatus;
  before?: unknown;
  after?: unknown;
  children?: DiffNode[];
}

const CORE_KEYS = new Set(["entityId", "name", "fullyQualifiedName", "version"]);

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function keyOf(value: Record<string, unknown>, fallback: Record<string, unknown>) {
  const keys = new Set([...Object.keys(value), ...Object.keys(fallback)]);
  return [...keys].sort();
}

function diffNode(key: string, path: string, before: unknown, after: unknown): DiffNode {
  if (before === undefined) {
    return { key, path, status: "added", after };
  }
  if (after === undefined) {
    return { key, path, status: "removed", before };
  }
  if (isPlainObject(before) && isPlainObject(after)) {
    const children = keyOf(before, after).map((childKey) =>
      diffNode(childKey, path ? `${path}.${childKey}` : childKey, before[childKey], after[childKey])
    );
    const changed = children.some((child) => child.status !== "unchanged");
    return {
      key,
      path,
      status: changed ? "changed" : "unchanged",
      before,
      after,
      children,
    };
  }
  return JSON.stringify(before) === JSON.stringify(after)
    ? { key, path, status: "unchanged", before, after }
    : { key, path, status: "changed", before, after };
}

/** 深度比较两份快照对象，返回顶层字段 diff 树（按变更优先排序） */
export function diffSnapshots(
  before: Record<string, unknown>,
  after: Record<string, unknown>
): { core: DiffNode[]; payload: DiffNode[] } {
  const core: DiffNode[] = [];
  const payload: DiffNode[] = [];
  for (const key of keyOf(before, after)) {
    const node = diffNode(key, key, before[key], after[key]);
    if (CORE_KEYS.has(key)) {
      core.push(node);
    } else {
      payload.push(node);
    }
  }
  const weight: Record<DiffStatus, number> = { changed: 0, added: 1, removed: 2, unchanged: 3 };
  const byWeight = (a: DiffNode, b: DiffNode) => weight[a.status] - weight[b.status];
  return {
    core: core.sort(byWeight),
    payload: payload.sort(byWeight),
  };
}
