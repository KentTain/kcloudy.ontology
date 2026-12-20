import type { Domain, EntityReference, OpenMetadataUser } from "@/ontology/api/om";

type ReferenceDisplaySource = Partial<
  Pick<EntityReference, "displayName" | "fullyQualifiedName" | "id" | "name">
> & {
  email?: string;
};

export interface EntityReferenceOption {
  label: string;
  reference: EntityReference;
  value: string;
}

export function entityReferenceDisplayName(
  reference?: ReferenceDisplaySource,
  fallback = "未命名"
) {
  return (
    reference?.displayName ||
    reference?.name ||
    reference?.fullyQualifiedName ||
    reference?.email ||
    reference?.id ||
    fallback
  );
}

export function userToReferenceOption(user: OpenMetadataUser): EntityReferenceOption {
  const reference: EntityReference = {
    displayName: user.displayName,
    fullyQualifiedName: user.fullyQualifiedName,
    id: user.id,
    name: user.name,
    type: "user",
  };

  return {
    label: user.displayName || user.name || user.email || "未命名用户",
    reference,
    value: user.id,
  };
}

export function domainToReferenceOption(domain: Domain): EntityReferenceOption {
  const reference: EntityReference = {
    displayName: domain.displayName,
    fullyQualifiedName: domain.fullyQualifiedName,
    id: domain.id,
    name: domain.name,
    type: "domain",
  };

  return {
    label: entityReferenceDisplayName(reference),
    reference,
    value: domain.fullyQualifiedName || domain.id || "",
  };
}

export function optionsFromReferences(
  references?: EntityReference[],
  prefer: "fqn" | "id" = "id"
): EntityReferenceOption[] {
  return (references ?? [])
    .map((reference) => ({
      label: entityReferenceDisplayName(reference),
      reference,
      value: referenceValue(reference, prefer),
    }))
    .filter((option) => Boolean(option.value));
}

export function mergeOptions<T extends { value: string }>(
  options: T[],
  selected: T[] | T | null | undefined
) {
  const map = new Map<string, T>();
  const selectedOptions = Array.isArray(selected) ? selected : selected ? [selected] : [];

  for (const option of [...selectedOptions, ...options]) {
    if (option.value) {
      map.set(option.value, option);
    }
  }

  return [...map.values()];
}

export function referencesFromOptions(options: EntityReferenceOption[]) {
  return options.length ? options.map((option) => option.reference) : undefined;
}

export function domainFqnsFromOptions(options: EntityReferenceOption[]) {
  const domains = options
    .map((option) => option.reference.fullyQualifiedName || option.reference.name || option.value)
    .filter((value): value is string => Boolean(value));

  return domains.length ? domains : undefined;
}

function referenceValue(reference: EntityReference, prefer: "fqn" | "id") {
  if (prefer === "fqn") {
    return reference.fullyQualifiedName || reference.id || "";
  }

  return reference.id || reference.fullyQualifiedName || reference.name || "";
}
