import type { GlossaryTerm, Tag, TagLabel } from "@/ontology/api/om";

export interface TagLabelOption {
  label: string;
  raw?: unknown;
  tag: TagLabel;
  value: string;
}

type DisplaySource = {
  displayName?: string;
  fullyQualifiedName?: string;
  name?: string;
  tagFQN?: string;
};

export function tagLabelDisplayName(source?: DisplaySource, fallback = "未命名") {
  return (
    source?.displayName || source?.name || source?.fullyQualifiedName || source?.tagFQN || fallback
  );
}

export function glossaryTermToOption(term: GlossaryTerm): TagLabelOption {
  const tagFQN = term.fullyQualifiedName || term.name;
  const tag: TagLabel = {
    description: term.description,
    displayName: term.displayName,
    name: term.name,
    source: "Glossary",
    style: term.style,
    tagFQN,
  };

  return {
    label: tagLabelDisplayName(term, "未命名术语"),
    raw: term,
    tag,
    value: tagFQN,
  };
}

export function tagToOption(tagEntity: Tag): TagLabelOption {
  const tagFQN = tagEntity.fullyQualifiedName || tagEntity.name;
  const tag: TagLabel = {
    description: tagEntity.description,
    displayName: tagEntity.displayName,
    name: tagEntity.name,
    source: "Classification",
    style: tagEntity.style,
    tagFQN,
  };

  return {
    label: tagLabelDisplayName(tagEntity, "未命名标签"),
    raw: tagEntity,
    tag,
    value: tagFQN,
  };
}

export function tagOptionsFromLabels(tags?: TagLabel[]): TagLabelOption[] {
  return (tags ?? [])
    .map((tag) => ({
      label: tagLabelDisplayName(tag),
      tag,
      value: tag.tagFQN,
    }))
    .filter((option) => Boolean(option.value));
}

export function tagOptionsFromFqns(
  fqns?: string[],
  source: TagLabel["source"] = "Classification"
): TagLabelOption[] {
  return (fqns ?? [])
    .map((tagFQN) => tagFQN.trim())
    .filter(Boolean)
    .map((tagFQN) => ({
      label: tagFQN,
      tag: {
        source,
        tagFQN,
      },
      value: tagFQN,
    }));
}

export function normalizeTagForSubmit(tag: TagLabel): TagLabel {
  return {
    description: tag.description,
    displayName: tag.displayName,
    labelType: tag.labelType,
    name: tag.name,
    source: tag.source,
    state: tag.state,
    style: tag.style,
    tagFQN: tag.tagFQN,
  };
}

export function mergeTagLabelOptions<T extends { value: string }>(
  options: T[],
  selected?: T[] | T | null
) {
  const selectedOptions = Array.isArray(selected) ? selected : selected ? [selected] : [];
  const map = new Map<string, T>();
  for (const option of [...selectedOptions, ...options]) {
    if (option.value) {
      map.set(option.value, option);
    }
  }
  return [...map.values()];
}

/** 系统标签族展示优先级（OM 无排序字段，前端定序）：认证 金>银>铜；分级 Tier1>…>Tier5 */
const TAG_FAMILY_VALUE_ORDER: Record<string, string[]> = {
  Certification: ["Certification.Gold", "Certification.Silver", "Certification.Bronze"],
  Tier: ["Tier.Tier1", "Tier.Tier2", "Tier.Tier3", "Tier.Tier4", "Tier.Tier5"],
};

/** 按所属分类的优先级定序下拉选项；未知分类原序返回，族外标签排末尾（稳定） */
export function sortTagOptionsByFamilyPriority<T extends { value: string }>(
  options: T[],
  parentFqn: string
): T[] {
  const order = TAG_FAMILY_VALUE_ORDER[parentFqn];
  if (!order) {
    return options;
  }
  const rank = (value: string) => {
    const index = order.indexOf(value);
    return index === -1 ? order.length : index;
  };
  return [...options].sort((a, b) => rank(a.value) - rank(b.value));
}
