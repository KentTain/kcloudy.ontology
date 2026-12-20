import type {
  EntityReference,
  EntityStatus,
  Glossary,
  GlossaryPatchOperation,
  GlossaryTerm,
  TagLabel,
  TermReference,
  TermRelation,
} from "@/ontology/api/om";

export const GLOSSARY_NAME_REGEX = /^[\p{L}\p{M}\w\- .&()]+$/u;

type GlossaryTermOptionLike = {
  label?: string;
  raw?: unknown;
  tag?: Pick<TagLabel, "displayName" | "name" | "tagFQN">;
  value: string;
};

export const GLOSSARY_STATUS_OPTIONS: Array<{
  label: string;
  value: EntityStatus | "all";
}> = [
  { label: "全部状态", value: "all" },
  { label: "Approved", value: "Approved" },
  { label: "Draft", value: "Draft" },
  { label: "InReview", value: "InReview" },
  { label: "Rejected", value: "Rejected" },
  { label: "Deprecated", value: "Deprecated" },
  { label: "Unprocessed", value: "Unprocessed" },
  { label: "Archived", value: "Archived" },
];

export function glossaryDisplayName(
  entity?: Pick<Glossary | GlossaryTerm, "displayName" | "name">
) {
  return entity?.displayName || entity?.name || "-";
}

export function normalizeGlossaryFqn(
  entity?: Pick<Glossary | GlossaryTerm, "fullyQualifiedName" | "name">
) {
  return entity?.fullyQualifiedName || entity?.name || "";
}

export function glossaryTermDetailPath(
  termOrFqn?: Pick<GlossaryTerm, "fullyQualifiedName" | "name"> | string,
  tab: string = "overview"
) {
  const fqn = typeof termOrFqn === "string" ? termOrFqn : normalizeGlossaryFqn(termOrFqn);
  if (!fqn) {
    return "/ontology/governance/glossary";
  }

  const base = `/ontology/governance/glossary/${encodeURIComponent(fqn)}`;
  return tab === "overview" ? base : `${base}/${encodeURIComponent(tab)}`;
}

export function glossaryReferenceFqn(value?: GlossaryTerm["glossary"]) {
  if (!value) {
    return "";
  }
  if (typeof value === "string") {
    return value;
  }
  return value.fullyQualifiedName || value.name || value.id || "";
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
    return "--";
  }

  return references.map(entityReferenceDisplayName).join("、");
}

export function tagDisplayName(tag?: TagLabel) {
  return tag?.displayName || tag?.name || tag?.tagFQN || "--";
}

export function tagsText(tags?: TagLabel[]) {
  if (!tags?.length) {
    return "--";
  }

  return tags.map(tagDisplayName).join("、");
}

export function isSystemProvider(entity?: Pick<Glossary | GlossaryTerm, "provider">) {
  return entity?.provider === "system";
}

export function canDeleteGlossary(glossary?: Glossary) {
  return Boolean(glossary?.id) && !isSystemProvider(glossary);
}

export function canManageGlossaryTerm(glossary?: Glossary, term?: GlossaryTerm) {
  return (
    Boolean(term?.id) &&
    glossary?.disabled !== true &&
    term?.deleted !== true &&
    term?.disabled !== true &&
    !isSystemProvider(term)
  );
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

export function tagsFromCsv(value: string): TagLabel[] | undefined {
  const tags = splitCsvValues(value).map((tagFQN) => ({
    labelType: "Manual",
    source: "Tag",
    state: "Confirmed",
    tagFQN,
  }));
  return tags.length ? tags : undefined;
}

export function tagsToCsv(tags?: TagLabel[]) {
  if (!tags?.length) {
    return "";
  }

  return tags
    .map((tag) => tag.tagFQN)
    .filter(Boolean)
    .join(", ");
}

export function relatedTermsToFqns(relatedTerms?: TermRelation[] | EntityReference[]) {
  if (!relatedTerms?.length) {
    return "";
  }

  return relatedTerms
    .map((item) => {
      if (isTermRelation(item)) {
        return item.term.fullyQualifiedName || item.term.name || item.term.id || "";
      }
      const reference = item as EntityReference;
      return reference.fullyQualifiedName || reference.name || reference.id || "";
    })
    .filter(Boolean)
    .join(", ");
}

export function termRelationsFromOptions(
  options: GlossaryTermOptionLike[],
  existingRelatedTerms?: TermRelation[] | EntityReference[]
) {
  const existingByKey = new Map<string, TermRelation>();
  for (const relation of normalizeTermRelations(existingRelatedTerms)) {
    for (const key of relationKeys(relation.term)) {
      existingByKey.set(key, relation);
    }
  }

  const relations = options
    .map((option) => {
      const existing = existingByKey.get(option.value);
      if (existing) {
        return existing;
      }

      const term = entityReferenceFromTermOption(option);
      if (!term) {
        return undefined;
      }

      return {
        relationType: "relatedTo",
        term,
      };
    })
    .filter((item): item is TermRelation => Boolean(item));

  return relations.length ? relations : undefined;
}

function isTermRelation(
  item: TermRelation | EntityReference
): item is TermRelation & { term: EntityReference } {
  return "term" in item && Boolean(item.term);
}

function normalizeTermRelations(relatedTerms?: TermRelation[] | EntityReference[]): TermRelation[] {
  return (relatedTerms ?? [])
    .map((item) => {
      if (isTermRelation(item)) {
        return {
          relationType: item.relationType || "relatedTo",
          term: item.term,
        };
      }

      return {
        relationType: "relatedTo",
        term: item as EntityReference,
      };
    })
    .filter((relation) => relationKeys(relation.term).length > 0);
}

function entityReferenceFromTermOption(
  option: GlossaryTermOptionLike
): EntityReference | undefined {
  const raw = isRecord(option.raw) ? option.raw : undefined;
  const id = stringValue(raw?.id);
  const name = stringValue(raw?.name) || option.tag?.name;
  const fullyQualifiedName =
    stringValue(raw?.fullyQualifiedName) || option.tag?.tagFQN || option.value;
  const displayName = stringValue(raw?.displayName) || option.tag?.displayName || option.label;

  if (!id && !name && !fullyQualifiedName) {
    return undefined;
  }

  return {
    displayName,
    fullyQualifiedName,
    id,
    name,
    type: "glossaryTerm",
  };
}

function relationKeys(reference?: EntityReference) {
  return [reference?.fullyQualifiedName, reference?.name, reference?.id].filter(
    (value): value is string => Boolean(value)
  );
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object";
}

function stringValue(value: unknown) {
  return typeof value === "string" && value ? value : undefined;
}

export function termReferencesFromRows(rows: TermReference[]) {
  const references = rows
    .map((row) => ({
      endpoint: row.endpoint?.trim(),
      name: row.name?.trim(),
    }))
    .filter((row) => row.name || row.endpoint);
  return references.length ? references : undefined;
}

export function normalizeOptionalString(value?: string) {
  const trimmed = value?.trim();
  return trimmed ? trimmed : undefined;
}

export function stripHtml(value?: string) {
  return (
    value
      ?.replace(/<[^>]*>/g, " ")
      .replace(/\s+/g, " ")
      .trim() ?? ""
  );
}

export function formatMetadataTime(value?: number) {
  if (!value) {
    return "--";
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "--";
  }

  return date.toLocaleString("zh-CN", {
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

export function statusLabel(status?: EntityStatus) {
  switch (status || "Approved") {
    case "Approved":
      return "已批准";
    case "Draft":
      return "草稿";
    case "InReview":
      return "审核中";
    case "Rejected":
      return "已拒绝";
    case "Deprecated":
      return "已废弃";
    case "Unprocessed":
      return "未处理";
    case "Archived":
      return "已归档";
    default:
      return status || "已批准";
  }
}

export function buildJsonPatch<T extends Record<string, unknown>>(
  original: T,
  next: Partial<T>
): GlossaryPatchOperation[] {
  const patch: GlossaryPatchOperation[] = [];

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
