import type {
  DataProduct,
  Domain,
  DomainPatchOperation,
  EntityReference,
  JsonPatchOperation,
  MetadataAsset,
  SearchQueryFilter,
  TagLabel,
} from "@/ontology/api/om";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import { normalizeTagForSubmit } from "@/ontology/components/om/common/tag-picker/tag-label-option";

export function domainDisplayName(domain?: Domain) {
  return domain?.displayName || domain?.name || domain?.fullyQualifiedName || "未命名域";
}

export function domainFqn(domain?: Domain) {
  return domain?.fullyQualifiedName || domain?.name || "";
}

export function entityDisplayName(entity?: EntityReference | MetadataAsset | DataProduct) {
  return entity?.displayName || entity?.name || entity?.fullyQualifiedName || entity?.id || "--";
}

export function encodeDomainFqn(fqn: string) {
  return fqn
    .split(".")
    .map((part) => encodeURIComponent(part))
    .join(".");
}

export function decodeDomainFqn(value: string | string[]) {
  const raw = Array.isArray(value) ? value.join("/") : value;
  return raw
    .split("/")
    .map((part) => decodeURIComponent(part))
    .join(".");
}

export function domainRoute(fqn: string, tab?: string) {
  const base = `/ontology/data-marketplace/domains/${encodeDomainFqn(fqn)}`;
  return tab ? `${base}/${tab}` : base;
}

export function splitDomainTags(tags: TagLabel[] = []) {
  return {
    classificationTags: tags.filter((tag) => tag.source !== "Glossary"),
    glossaryTerms: tags.filter((tag) => tag.source === "Glossary"),
  };
}

export function tagDisplayName(tag?: TagLabel) {
  return tag?.displayName || tag?.name || tag?.tagFQN || "--";
}

export function formatMetadataTime(value?: number | string) {
  if (!value) {
    return "--";
  }

  const time =
    typeof value === "number" ? (value > 10_000_000_000 ? value : value * 1000) : Date.parse(value);
  if (Number.isNaN(time)) {
    return "--";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(time);
}

export function domainTypeLabel(type?: string) {
  switch (type) {
    case "Consumer-aligned":
      return "消费者对齐";
    case "Source-aligned":
      return "来源对齐";
    case "Aggregate":
      return "聚合";
    default:
      return type || "--";
  }
}

export function referencesText(references?: EntityReference[]) {
  return references?.length
    ? references.map((reference) => entityDisplayName(reference)).join("、")
    : "--";
}

export function referenceToExpertName(reference: EntityReference) {
  return reference.name || reference.fullyQualifiedName || reference.displayName || "";
}

export function createPatch<T extends Record<string, unknown>>(
  current: T,
  next: T,
  keys: Array<keyof T>
): JsonPatchOperation[] {
  return keys
    .filter((key) => !isEqualValue(current[key], next[key]))
    .map((key) => {
      const path = `/${String(key)}`;
      if (next[key] === undefined || next[key] === null) {
        return { op: "remove", path };
      }
      return {
        op: current[key] === undefined ? "add" : "replace",
        path,
        value: next[key],
      };
    });
}

export function createDomainPatch(current: Domain, next: Partial<Domain>): DomainPatchOperation[] {
  return createPatch(
    {
      description: current.description,
      displayName: current.displayName,
      domainType: current.domainType,
      experts: current.experts,
      owners: current.owners,
      tags: current.tags ?? [],
    },
    {
      description: next.description,
      displayName: next.displayName,
      domainType: next.domainType,
      experts: next.experts,
      owners: next.owners,
      tags: next.tags ?? [],
    },
    ["displayName", "description", "domainType", "owners", "experts", "tags"]
  );
}

export function normalizeTagOptionsForSubmit(options: TagLabelOption[]) {
  return options.map((option) => normalizeTagForSubmit(option.tag));
}

export function buildDomainScopedAssetFilter(domainFqnValue: string): SearchQueryFilter {
  return {
    query: {
      bool: {
        must: [
          {
            bool: {
              should: [
                {
                  term: {
                    "domains.fullyQualifiedName": domainFqnValue,
                  },
                },
                {
                  prefix: {
                    "domains.fullyQualifiedName": `${domainFqnValue}.`,
                  },
                },
              ],
            },
          },
        ],
        must_not: [
          {
            terms: {
              entityType: ["dataProduct", "tableColumn"],
            },
          },
        ],
      },
    },
  };
}

export function buildDomainScopedDataProductFilter(domainFqnValue: string): SearchQueryFilter {
  return {
    query: {
      bool: {
        must: [
          {
            bool: {
              should: [
                {
                  term: {
                    "domains.fullyQualifiedName": domainFqnValue,
                  },
                },
                {
                  prefix: {
                    "domains.fullyQualifiedName": `${domainFqnValue}.`,
                  },
                },
              ],
            },
          },
        ],
      },
    },
  };
}

export function buildAssetPickerExcludeFilter(domainFqnValue: string): SearchQueryFilter {
  return {
    query: {
      bool: {
        must: [
          {
            bool: {
              must_not: [
                {
                  term: {
                    "domains.fullyQualifiedName": domainFqnValue,
                  },
                },
              ],
            },
          },
          {
            bool: {
              must_not: [
                {
                  terms: {
                    entityType: ["tableColumn"],
                  },
                },
              ],
            },
          },
        ],
      },
    },
  };
}

function isEqualValue(left: unknown, right: unknown) {
  return JSON.stringify(left ?? null) === JSON.stringify(right ?? null);
}
