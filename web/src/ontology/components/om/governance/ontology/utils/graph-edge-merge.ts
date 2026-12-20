import type { GlossaryTermRelationType } from "@/ontology/api/om";
import type { OntologyEdge } from "../types";

export interface MergedOntologyEdge {
  from: string;
  inverseRelationType?: string;
  isBidirectional: boolean;
  relationType: string;
  to: string;
}

function buildRelationMaps(relationTypes: GlossaryTermRelationType[] = []) {
  const inverseMap: Record<string, string> = {
    childOf: "parentOf",
    parentOf: "childOf",
  };
  const symmetricSet = new Set<string>(["relatedTo"]);

  for (const relationType of relationTypes) {
    if (relationType.inverseRelation) {
      inverseMap[relationType.name] = relationType.inverseRelation;
      inverseMap[relationType.inverseRelation] = relationType.name;
    }
    if (relationType.isSymmetric) {
      symmetricSet.add(relationType.name);
    }
  }

  return { inverseMap, symmetricSet };
}

export function mergeOntologyEdges(
  inputEdges: OntologyEdge[],
  relationTypes: GlossaryTermRelationType[] = []
): MergedOntologyEdge[] {
  const { inverseMap, symmetricSet } = buildRelationMaps(relationTypes);
  const pairGroups = new Map<string, OntologyEdge[]>();

  for (const edge of inputEdges) {
    const pairKey = [edge.from, edge.to].sort().join("::");
    const group = pairGroups.get(pairKey) ?? [];
    group.push(edge);
    pairGroups.set(pairKey, group);
  }

  const result: MergedOntologyEdge[] = [];
  for (const group of pairGroups.values()) {
    const consumed = new Set<number>();
    for (let index = 0; index < group.length; index += 1) {
      if (consumed.has(index)) {
        continue;
      }
      const edge = group[index];
      if (!edge) {
        continue;
      }

      let matchIndex = -1;
      for (let nextIndex = index + 1; nextIndex < group.length; nextIndex += 1) {
        const other = group[nextIndex];
        if (!other || consumed.has(nextIndex) || other.from !== edge.to || other.to !== edge.from) {
          continue;
        }
        const symmetricMatch =
          symmetricSet.has(edge.relationType) && other.relationType === edge.relationType;
        const inverseMatch =
          inverseMap[edge.relationType] === other.relationType ||
          inverseMap[other.relationType] === edge.relationType;
        if (symmetricMatch || inverseMatch) {
          matchIndex = nextIndex;
          break;
        }
      }

      consumed.add(index);
      const match = matchIndex >= 0 ? group[matchIndex] : undefined;
      if (match) {
        consumed.add(matchIndex);
      }
      result.push({
        from: edge.from,
        inverseRelationType:
          match && match.relationType !== edge.relationType
            ? match.relationType
            : edge.inverseRelationType,
        isBidirectional: Boolean(match),
        relationType: edge.relationType,
        to: edge.to,
      });
    }
  }

  return result;
}
