import type {
  EntityReference,
  Glossary,
  GlossaryTerm,
  GlossaryTermRelationType,
  MetadataAsset,
} from "@/ontology/api/om";

export type OntologyScope = "global" | "glossary" | "term";
export type GraphViewMode = "crossGlossary" | "hierarchy" | "overview";
export type LayoutType = "circular" | "hierarchical";
export type ExplorationMode = "data" | "hierarchy" | "model";
export type OntologyDataSource = "database" | "rdf";

export interface OntologyNode {
  assetCount?: number;
  description?: string;
  entityRef?: EntityReference;
  fullyQualifiedName?: string;
  glossaryId?: string;
  glossaryName?: string;
  group?: string;
  id: string;
  isLoadingAssets?: boolean;
  label: string;
  loadedAssetCount?: number;
  originalGlossary?: string;
  originalLabel?: string;
  originalNode?: OntologyNode;
  owners?: EntityReference[];
  searchSource?: Record<string, unknown>;
  termId?: string;
  type: string;
}

export interface OntologyEdge {
  from: string;
  inverseRelationType?: string;
  label: string;
  relationType: string;
  to: string;
}

export interface OntologyGraphData {
  edges: OntologyEdge[];
  nodes: OntologyNode[];
}

export interface GraphFilters {
  glossaryIds: string[];
  relationTypes: string[];
  searchQuery: string;
  showCrossGlossaryOnly: boolean;
  showIsolatedNodes: boolean;
  viewMode: GraphViewMode;
}

export interface GraphSettings {
  layout: LayoutType;
  showEdgeLabels: boolean;
}

export interface HierarchyComboInfo {
  glossaryId: string;
  id: string;
  label: string;
}

export interface HierarchyNode extends OntologyNode {
  glossaryId: string;
  id: string;
  originalGlossary?: string;
  originalNode: OntologyNode;
  termId: string;
}

export interface HierarchyGraphResult {
  combos: HierarchyComboInfo[];
  edges: OntologyEdge[];
  nodes: HierarchyNode[];
}

export interface OntologyStats {
  isolatedCount: number;
  metricCount: number;
  relationCount: number;
  source: OntologyDataSource;
  termCount: number;
}

export interface OntologyExplorerState {
  assetGraphData: OntologyGraphData | null;
  dataSource: OntologyDataSource;
  error: string | null;
  glossaries: Glossary[];
  graphData: OntologyGraphData | null;
  hasMoreTerms: boolean;
  loadedTermCount: number;
  loading: boolean;
  loadingMore: boolean;
  rdfEnabled: boolean;
  relationTypes: GlossaryTermRelationType[];
  termAssetCounts: Record<string, number>;
  terms: GlossaryTerm[];
  totalTermCount: number;
}

export interface AssetLoadState {
  from: number;
  loaded: number;
  total: number;
}

export type OntologyEntityNode = OntologyNode & {
  asset?: MetadataAsset;
};
