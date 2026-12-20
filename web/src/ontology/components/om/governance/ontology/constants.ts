import type { GraphFilters, GraphSettings } from "./types";

export const ONTOLOGY_TERMS_PAGE_SIZE = 300;
export const DATA_MODE_ASSET_LOAD_PAGE_SIZE = 1000;
export const DATA_MODE_MAX_RENDER_COUNT = 3500;
export const GLOSSARY_TERM_ASSET_COUNT_FETCH_CONCURRENCY = 4;
export const MIN_ZOOM = 0.001;
export const MAX_ZOOM = 3;
export const PRACTICAL_MIN_ZOOM = 0.15;
export const DEFAULT_ZOOM = 0.9;
export const FIT_VIEW_MAX_ZOOM = 0.8;

export const ASSET_NODE_TYPE = "dataAsset";
export const ASSET_RELATION_TYPE = "hasGlossaryTerm";
export const METRIC_NODE_TYPE = "metric";
export const METRIC_RELATION_TYPE = "metricFor";
export const ONTOLOGY_AUTOCOMPLETE_ALL_ID = "__all__";

export const DEFAULT_FILTERS: GraphFilters = {
  glossaryIds: [],
  relationTypes: [],
  searchQuery: "",
  showCrossGlossaryOnly: false,
  showIsolatedNodes: true,
  viewMode: "overview",
};

export const DEFAULT_SETTINGS: GraphSettings = {
  layout: "hierarchical",
  showEdgeLabels: true,
};

export const GLOSSARY_COLORS = [
  "#3062d4",
  "#059669",
  "#dc2626",
  "#0891b2",
  "#4f46e5",
  "#ca8a04",
  "#be185d",
  "#0d9488",
  "#b54708",
  "#6938ef",
];

export const RELATION_COLORS: Record<string, string> = {
  broader: "#067647",
  calculatedFrom: "#6938ef",
  childOf: "#fc3d4e",
  componentOf: "#026aa2",
  composedOf: "#026aa2",
  containedIn: "#026aa2",
  contains: "#026aa2",
  dependsOn: "#b42318",
  derivedFrom: "#bc1b06",
  hasA: "#026aa2",
  hasGlossaryTerm: "#107569",
  hasPart: "#e52a3b",
  instanceOf: "#067647",
  isA: "#067647",
  managedBy: "#fc3d4e",
  manages: "#fc3d4e",
  metricFor: "#026aa2",
  narrower: "#4e5ba6",
  ownedBy: "#6938ef",
  owns: "#6938ef",
  parentOf: "#fc3d4e",
  partOf: "#026aa2",
  related: "#fc3d4e",
  relatedTo: "#fc3d4e",
  seeAlso: "#c11574",
  synonym: "#b42318",
  typeOf: "#067647",
  usedBy: "#b54708",
  usedToCalculate: "#ba24d5",
};

export function withoutOntologyAutocompleteAll(ids: string[]) {
  return ids.filter((id) => id !== ONTOLOGY_AUTOCOMPLETE_ALL_ID);
}
