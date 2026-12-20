import type {
  CreateDataContractRequest,
  DataContractColumn,
  DataContractEntity,
  DataContractPolicy,
  DataContractQualityRule,
  DataContractSemanticsRule,
  JsonPatchOperation,
  SettingsEntityReference,
  TableColumn,
} from "@/ontology/api/om";

const CONTRACT_CREATE_KEYS = [
  "description",
  "displayName",
  "effectiveFrom",
  "effectiveUntil",
  "entity",
  "entityStatus",
  "name",
  "odcsQualityRules",
  "owners",
  "qualityExpectations",
  "reviewers",
  "schema",
  "security",
  "semantics",
  "sla",
  "sourceUrl",
  "termsOfUse",
];

export function contractDisplayName(contract?: DataContractEntity) {
  return contract?.displayName || contract?.name || "数据契约";
}

export function normalizeContractName(value: string) {
  return value.trim().replace(/[^\w.-]+/g, "_");
}

export function columnsToContractColumns(
  columns: Array<TableColumn | DataContractColumn> | undefined
): DataContractColumn[] {
  return (columns ?? []).map((column) => compactColumn(column));
}

export function parseReferenceJson(value: string): SettingsEntityReference[] {
  const text = value.trim();
  if (!text) {
    return [];
  }

  const parsed = JSON.parse(text) as SettingsEntityReference[];
  return Array.isArray(parsed) ? parsed.filter((item) => item?.id) : [];
}

export function splitCsv(value: string) {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function compactSemantics(items: DataContractSemanticsRule[]) {
  return items.filter((item) => item.name?.trim() && item.rule?.trim());
}

export function compactPolicies(items: DataContractPolicy[]) {
  return items
    .map((item) => ({
      ...item,
      identities: item.identities?.filter(Boolean),
      rowFilters: item.rowFilters?.filter((filter) => filter.columnName && filter.values?.length),
    }))
    .filter(
      (item) => item.accessPolicy?.trim() || item.identities?.length || item.rowFilters?.length
    );
}

export function compactQualityRules(items: DataContractQualityRule[]) {
  return items.filter(
    (item) => item.id?.trim() || item.name?.trim() || item.rule?.trim() || item.query?.trim()
  );
}

export function sanitizeCreateContract(value: Record<string, unknown>): CreateDataContractRequest {
  const result: Record<string, unknown> = {};
  for (const key of CONTRACT_CREATE_KEYS) {
    const item = value[key];
    if (item === undefined || item === null || item === "") {
      continue;
    }
    if (Array.isArray(item) && item.length === 0) {
      continue;
    }
    result[key] = item;
  }

  return result as unknown as CreateDataContractRequest;
}

function compactColumn(column: TableColumn | DataContractColumn): DataContractColumn {
  const children = columnsToContractColumns(column.children);
  const result: DataContractColumn = {
    name: column.name,
  };

  assignDefined(result, "children", children.length ? children : undefined);
  assignDefined(result, "constraint", column.constraint);
  assignDefined(result, "dataType", column.dataType);
  assignDefined(result, "dataTypeDisplay", column.dataTypeDisplay);
  assignDefined(result, "description", column.description);
  assignDefined(result, "displayName", column.displayName);
  assignDefined(result, "fullyQualifiedName", column.fullyQualifiedName);

  return result;
}

function assignDefined<T extends object, K extends string>(target: T, key: K, value: unknown) {
  if (value !== undefined && value !== null && value !== "") {
    (target as Record<string, unknown>)[key] = value;
  }
}

export function buildContractPatch(
  current: DataContractEntity,
  next: CreateDataContractRequest
): JsonPatchOperation[] {
  const patch: JsonPatchOperation[] = [];
  const currentRecord = normalizeContractForPatch(current);
  const nextRecord = next as unknown as Record<string, unknown>;
  for (const key of CONTRACT_CREATE_KEYS) {
    const nextValue = nextRecord[key];
    if (nextValue === undefined) {
      continue;
    }
    if (key === "description" && typeof nextValue === "string") {
      appendTextPatch(patch, key, current.description, nextValue);
      continue;
    }
    if (key === "termsOfUse" && typeof nextValue === "string") {
      appendTermsOfUsePatch(patch, current.termsOfUse, nextValue);
      continue;
    }
    const currentValue = currentRecord[key];
    if (JSON.stringify(currentValue ?? null) === JSON.stringify(nextValue)) {
      continue;
    }

    patch.push({
      op: currentValue === undefined ? "add" : "replace",
      path: `/${key}`,
      value: nextValue,
    });
  }

  return patch;
}

function appendTextPatch(
  patch: JsonPatchOperation[],
  key: string,
  currentValue: string | undefined,
  nextValue: string
) {
  if ((currentValue ?? "") === nextValue) {
    return;
  }

  patch.push({
    op: currentValue === undefined ? "add" : "replace",
    path: `/${key}`,
    value: nextValue,
  });
}

function appendTermsOfUsePatch(
  patch: JsonPatchOperation[],
  currentValue: DataContractEntity["termsOfUse"],
  nextContent: string
) {
  if ((termsOfUseContent(currentValue) ?? "") === nextContent) {
    return;
  }
  if (currentValue && typeof currentValue === "object" && currentValue.inherited !== true) {
    patch.push({
      op: currentValue.content === undefined ? "add" : "replace",
      path: "/termsOfUse/content",
      value: nextContent,
    });
    return;
  }
  if (typeof currentValue === "string") {
    patch.push({
      op: "replace",
      path: "/termsOfUse",
      value: nextContent,
    });
    return;
  }
  if (!nextContent) {
    return;
  }

  patch.push({
    op: "add",
    path: "/termsOfUse",
    value: { content: nextContent },
  });
}

function normalizeContractForPatch(contract: DataContractEntity): Record<string, unknown> {
  const result = sanitizeCreateContract({
    description: contract.description,
    displayName: contract.displayName || contract.name,
    effectiveFrom: contract.effectiveFrom,
    effectiveUntil: contract.effectiveUntil,
    entity: normalizeReference(contract.entity),
    entityStatus: contract.entityStatus || contract.status,
    name: contract.name,
    odcsQualityRules: compactQualityRules(contract.odcsQualityRules ?? []),
    owners: normalizeReferences(contract.owners),
    qualityExpectations: normalizeReferences(contract.qualityExpectations),
    reviewers: normalizeReferences(contract.reviewers),
    schema: columnsToContractColumns(contract.schema),
    security: contract.security,
    semantics: compactSemantics(contract.semantics ?? []),
    sla: contract.sla,
    sourceUrl: contract.sourceUrl,
    termsOfUse: termsOfUseContent(contract.termsOfUse),
  });

  return result as unknown as Record<string, unknown>;
}

function normalizeReferences(references?: SettingsEntityReference[]) {
  const result = references
    ?.map(normalizeReference)
    .filter((reference): reference is SettingsEntityReference =>
      Boolean(reference?.id || reference?.fullyQualifiedName || reference?.name)
    );

  return result?.length ? result : undefined;
}

function normalizeReference(reference?: SettingsEntityReference) {
  if (!reference) {
    return undefined;
  }

  const result: SettingsEntityReference = {};
  assignDefined(result, "id", reference.id);
  assignDefined(result, "type", reference.type);
  assignDefined(result, "name", reference.name);
  assignDefined(result, "displayName", reference.displayName);
  assignDefined(result, "fullyQualifiedName", reference.fullyQualifiedName);

  return result;
}

function termsOfUseContent(value: DataContractEntity["termsOfUse"]) {
  if (!value) {
    return undefined;
  }

  return typeof value === "string" ? value : value.content;
}
