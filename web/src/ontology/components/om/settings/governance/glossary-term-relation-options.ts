import {
  type GlossaryTermRelationType,
  RelationCardinality,
  RelationCategory,
} from "@/ontology/api/om";

export interface RelationSelectOption<T extends string = string> {
  label: string;
  value: T;
}

export interface GlossaryTermRelationFormValues {
  cardinality: RelationCardinality;
  category: RelationCategory;
  color?: string;
  description?: string;
  displayName: string;
  inverseRelation?: string;
  isCrossGlossaryAllowed: boolean;
  isSymmetric: boolean;
  isTransitive: boolean;
  name: string;
  rdfPredicate?: string;
  sourceMax?: number | null;
  targetMax?: number | null;
}

export const categoryOptions: RelationSelectOption<RelationCategory>[] = [
  { label: "层次", value: RelationCategory.Hierarchical },
  { label: "关联", value: RelationCategory.Associative },
  { label: "等价", value: RelationCategory.Equivalence },
];

export const cardinalityOptions: RelationSelectOption<RelationCardinality>[] = [
  { label: "一对一", value: RelationCardinality.OneToOne },
  { label: "一对多", value: RelationCardinality.OneToMany },
  { label: "多对一", value: RelationCardinality.ManyToOne },
  { label: "多对多", value: RelationCardinality.ManyToMany },
  { label: "自定义", value: RelationCardinality.Custom },
];

export const customColorOptions: RelationSelectOption[] = [
  { label: "橙色", value: "#bc1b06" },
  { label: "灰色", value: "#535862" },
  { label: "玫瑰色", value: "#107569" },
  { label: "蓝绿色", value: "#7839ee" },
  { label: "苔绿色", value: "#4f7a21" },
  { label: "青色", value: "#0e7090" },
  { label: "紫罗兰色", value: "#e31b54" },
];

const relationMeta: Record<string, { color: string; label: string }> = {
  antonym: { color: "#b54708", label: "Antonym" },
  broader: { color: "#067647", label: "Broader" },
  calculatedFrom: { color: "#6938ef", label: "Calculated From" },
  childOf: { color: "#fc3d4e", label: "Child Of" },
  componentOf: { color: "#026aa2", label: "Component Of" },
  composedOf: { color: "#026aa2", label: "Composed Of" },
  containedIn: { color: "#026aa2", label: "Contained In" },
  contains: { color: "#026aa2", label: "Contains" },
  dependsOn: { color: "#b42318", label: "Depends On" },
  derivedFrom: { color: "#bc1b06", label: "Derived From" },
  hasA: { color: "#026aa2", label: "Has A" },
  hasGlossaryTerm: { color: "#107569", label: "Tagged With" },
  hasPart: { color: "#e52a3b", label: "Has Part" },
  hasTypes: { color: "#067647", label: "Has Types" },
  instanceOf: { color: "#067647", label: "Instance Of" },
  isA: { color: "#067647", label: "Is A" },
  managedBy: { color: "#fc3d4e", label: "Managed By" },
  manages: { color: "#fc3d4e", label: "Manages" },
  metricFor: { color: "#026aa2", label: "Metric For" },
  narrower: { color: "#4e5ba6", label: "Narrower" },
  ownedBy: { color: "#6938ef", label: "Owned By" },
  owns: { color: "#6938ef", label: "Owns" },
  parentOf: { color: "#fc3d4e", label: "Parent Of" },
  partOf: { color: "#026aa2", label: "Part Of" },
  related: { color: "#fc3d4e", label: "Related" },
  relatedTo: { color: "#fc3d4e", label: "Related To" },
  seeAlso: { color: "#c11574", label: "See Also" },
  synonym: { color: "#b42318", label: "Synonym" },
  typeOf: { color: "#067647", label: "Type Of" },
  usedBy: { color: "#b54708", label: "Used By" },
};

const colorMetaByHex = new Map<string, string>([
  ["#fc3d4e", "蓝色"],
  ["#b42318", "红色"],
  ["#b54708", "黄色"],
  ["#067647", "绿色"],
  ["#4e5ba6", "蓝灰色"],
  ["#026aa2", "浅蓝色"],
  ["#e52a3b", "深蓝色"],
  ["#6938ef", "紫色"],
  ["#ba24d5", "洋红色"],
  ["#c11574", "粉色"],
  ["#bc1b06", "橙色"],
  ["#107569", "玫瑰色"],
  ["#535862", "灰色"],
  ["#e31b54", "紫罗兰色"],
  ["#7839ee", "蓝绿色"],
  ["#4f7a21", "苔绿色"],
  ["#0e7090", "青色"],
]);

export const cardinalityLimits: Record<
  RelationCardinality,
  { sourceMax: number | null; targetMax: number | null }
> = {
  [RelationCardinality.OneToOne]: { sourceMax: 1, targetMax: 1 },
  [RelationCardinality.OneToMany]: { sourceMax: 1, targetMax: null },
  [RelationCardinality.ManyToOne]: { sourceMax: null, targetMax: 1 },
  [RelationCardinality.ManyToMany]: { sourceMax: null, targetMax: null },
  [RelationCardinality.Custom]: { sourceMax: null, targetMax: null },
};

export function defaultGlossaryTermRelationFormValues(): GlossaryTermRelationFormValues {
  return {
    cardinality: RelationCardinality.ManyToMany,
    category: RelationCategory.Associative,
    color: undefined,
    description: "",
    displayName: "",
    inverseRelation: "",
    isCrossGlossaryAllowed: true,
    isSymmetric: false,
    isTransitive: false,
    name: "",
    rdfPredicate: "",
    sourceMax: undefined,
    targetMax: undefined,
  };
}

export function deriveCardinality(
  sourceMax?: number | null,
  targetMax?: number | null
): RelationCardinality {
  if (sourceMax === null || sourceMax === undefined) {
    if (targetMax === null || targetMax === undefined) {
      return RelationCardinality.ManyToMany;
    }
    if (targetMax === 1) {
      return RelationCardinality.ManyToOne;
    }
  }

  if (sourceMax === 1) {
    if (targetMax === 1) {
      return RelationCardinality.OneToOne;
    }
    if (targetMax === null || targetMax === undefined) {
      return RelationCardinality.OneToMany;
    }
  }

  return RelationCardinality.Custom;
}

export function applyCardinalityDefaults(
  relation: GlossaryTermRelationType
): GlossaryTermRelationType {
  const cardinality =
    relation.cardinality ?? deriveCardinality(relation.sourceMax, relation.targetMax);

  if (cardinality === RelationCardinality.Custom) {
    return { ...relation, cardinality };
  }

  return {
    ...relation,
    cardinality,
    ...cardinalityLimits[cardinality],
  };
}

export function formValuesFromRelation(
  relation: GlossaryTermRelationType
): GlossaryTermRelationFormValues {
  const normalized = applyCardinalityDefaults(relation);

  return {
    cardinality: normalized.cardinality ?? RelationCardinality.ManyToMany,
    category: normalized.category,
    color: normalized.color,
    description: normalized.description ?? "",
    displayName: normalized.displayName,
    inverseRelation: normalized.inverseRelation ?? "",
    isCrossGlossaryAllowed: normalized.isCrossGlossaryAllowed ?? true,
    isSymmetric: normalized.isSymmetric ?? false,
    isTransitive: normalized.isTransitive ?? false,
    name: normalized.name,
    rdfPredicate: normalized.rdfPredicate ?? "",
    sourceMax: normalized.sourceMax,
    targetMax: normalized.targetMax,
  };
}

export function normalizeRelationFormValues(
  values: GlossaryTermRelationFormValues
): GlossaryTermRelationType {
  const normalized: GlossaryTermRelationType = {
    cardinality: values.cardinality,
    category: values.category,
    displayName: values.displayName.trim(),
    isCrossGlossaryAllowed: values.isCrossGlossaryAllowed,
    isSymmetric: values.isSymmetric,
    isSystemDefined: false,
    isTransitive: values.isTransitive,
    name: values.name.trim(),
  };

  const description = values.description?.trim();
  const inverseRelation = values.inverseRelation?.trim();
  const rdfPredicate = values.rdfPredicate?.trim();

  if (description) {
    normalized.description = description;
  }
  if (inverseRelation) {
    normalized.inverseRelation = inverseRelation;
  }
  if (rdfPredicate) {
    normalized.rdfPredicate = rdfPredicate;
  }
  if (values.color) {
    normalized.color = values.color;
  }

  if (values.cardinality === RelationCardinality.Custom) {
    normalized.sourceMax = values.sourceMax ?? null;
    normalized.targetMax = values.targetMax ?? null;
    return normalized;
  }

  return {
    ...normalized,
    ...cardinalityLimits[values.cardinality],
  };
}

export function getCategoryLabel(category?: RelationCategory) {
  return categoryOptions.find((option) => option.value === category)?.label ?? category ?? "--";
}

export function getCardinalityLabel(cardinality?: RelationCardinality) {
  return (
    cardinalityOptions.find((option) => option.value === cardinality)?.label ?? cardinality ?? "--"
  );
}

export function getEffectiveRelationColor(relation: GlossaryTermRelationType) {
  const metaColor = relationMeta[relation.name]?.color;
  return relation.isSystemDefined ? (metaColor ?? relation.color) : (relation.color ?? metaColor);
}

export function getColorLabel(color?: string) {
  if (!color) {
    return "--";
  }

  return colorMetaByHex.get(color.toLowerCase()) ?? color;
}
