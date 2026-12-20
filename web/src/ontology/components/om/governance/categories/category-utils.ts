import type { Classification, EntityReference, JsonPatchOperation, Tag } from "@/ontology/api/om";

export const TAG_NAME_REGEX = /^[\p{L}\p{M}\w\- .&()]+$/u;

export function categoryDisplayName(
  entity?: Pick<Classification | Tag, "displayName" | "fullyQualifiedName" | "name">
) {
  return entity?.displayName || entity?.name || entity?.fullyQualifiedName || "-";
}

export function entityReferenceDisplayName(reference?: EntityReference) {
  return (
    reference?.displayName ||
    reference?.name ||
    reference?.fullyQualifiedName ||
    reference?.id ||
    "-"
  );
}

export function entityReferencesText(references?: EntityReference[]) {
  if (!references?.length) {
    return "-";
  }

  return references.map(entityReferenceDisplayName).join("、");
}

export function isSystemProvider(entity?: Pick<Classification | Tag, "provider">) {
  return entity?.provider === "system";
}

export function isTierClassification(entity?: Pick<Classification, "name">) {
  return entity?.name === "Tier";
}

export function normalizeFqn(entity?: Pick<Classification | Tag, "fullyQualifiedName" | "name">) {
  return entity?.fullyQualifiedName || entity?.name || "";
}

export function splitCsvValues(value: string) {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function referencesFromCsv(value: string): EntityReference[] | undefined {
  const references = splitCsvValues(value).map((item) => ({
    fullyQualifiedName: item,
    name: item,
  }));
  return references.length ? references : undefined;
}

export function referencesToCsv(references?: EntityReference[] | string[]) {
  if (!references?.length) {
    return "";
  }

  return references
    .map((reference) =>
      typeof reference === "string"
        ? reference
        : reference.fullyQualifiedName || reference.name || reference.id || ""
    )
    .filter(Boolean)
    .join(", ");
}

export function domainsFromCsv(value: string) {
  const domains = splitCsvValues(value);
  return domains.length ? domains : undefined;
}

export function normalizeOptionalString(value?: string) {
  const trimmed = value?.trim();
  return trimmed ? trimmed : undefined;
}

export function buildJsonPatch<T extends Record<string, unknown>>(
  original: T,
  next: Partial<T>
): JsonPatchOperation[] {
  const patch: JsonPatchOperation[] = [];

  for (const [key, value] of Object.entries(next)) {
    const originalValue = original[key];
    if (JSON.stringify(originalValue ?? null) === JSON.stringify(value ?? null)) {
      continue;
    }

    if (value === undefined) {
      patch.push({
        op: "remove",
        path: `/${escapeJsonPointer(key)}`,
      });
      continue;
    }

    patch.push({
      op: originalValue === undefined ? "add" : "replace",
      path: `/${escapeJsonPointer(key)}`,
      value,
    });
  }

  return patch;
}

function escapeJsonPointer(value: string) {
  return value.replace(/~/g, "~0").replace(/\//g, "~1");
}

export function conflictMessage(error: unknown, fallback: string) {
  if (error instanceof Error && /409|conflict|already/i.test(error.message)) {
    return "名称已存在，请使用其它名称";
  }

  return error instanceof Error ? error.message : fallback;
}
