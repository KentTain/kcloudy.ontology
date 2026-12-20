import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";
import { toast } from "vue-sonner";

import {
  ApiError,
  type Glossary,
  type GlossaryTerm,
  type GlossaryTermRelationType,
  metadataClient,
  RelationCategory,
} from "@/ontology/api/om";
import {
  DATA_MODE_ASSET_LOAD_PAGE_SIZE,
  DEFAULT_FILTERS,
  DEFAULT_SETTINGS,
  ONTOLOGY_TERMS_PAGE_SIZE,
} from "../constants";
import type {
  AssetLoadState,
  ExplorationMode,
  GraphFilters,
  GraphSettings,
  OntologyDataSource,
  OntologyGraphData,
  OntologyNode,
  OntologyScope,
} from "../types";
import {
  buildAssetGraphForTerm,
  buildGraphFromAllTerms,
  convertRdfGraphToOntologyGraph,
  isRdfGraphLabelQualityUsable,
  isTermNode,
  mergeMetricsIntoGraph,
} from "../utils/graph-builders";
import { deriveOntologyGraph } from "../utils/graph-derived";

const MODEL_TERM_FIELDS = ["relatedTerms", "children", "parent", "owners"];
const MAX_SAFE_PAGES = 50;

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

function createDefaultFilters(): GraphFilters {
  return { ...DEFAULT_FILTERS };
}

function createDefaultSettings(): GraphSettings {
  return { ...DEFAULT_SETTINGS };
}

function mergeGraphData(
  left: OntologyGraphData | null,
  right: OntologyGraphData
): OntologyGraphData {
  if (!left) {
    return right;
  }

  const nodes = [...left.nodes];
  const nodeIds = new Set(nodes.map((node) => node.id));
  for (const node of right.nodes) {
    if (!nodeIds.has(node.id)) {
      nodeIds.add(node.id);
      nodes.push(node);
    }
  }

  const edges = [...left.edges];
  const edgeKeys = new Set(edges.map((edge) => `${edge.from}-${edge.to}-${edge.relationType}`));
  for (const edge of right.edges) {
    const key = `${edge.from}-${edge.to}-${edge.relationType}`;
    if (!edgeKeys.has(key)) {
      edgeKeys.add(key);
      edges.push(edge);
    }
  }

  return { edges, nodes };
}

async function fetchAllGlossaries(signal?: AbortSignal) {
  const collected: Glossary[] = [];
  let after: string | undefined;
  let pages = 0;
  do {
    const response = await metadataClient.api.glossary.listGlossaries({
      after,
      fields: ["owners", "tags", "termCount"],
      limit: 100,
      signal,
    });
    collected.push(...response.data);
    after = response.paging?.after;
    pages += 1;
  } while (after && pages < 500);

  return collected;
}

async function fetchAllTermsForGlossary(
  glossary: Glossary,
  signal?: AbortSignal,
  fields: string[] = MODEL_TERM_FIELDS
) {
  const terms: GlossaryTerm[] = [];
  let after: string | undefined;
  let pages = 0;
  do {
    const response = await metadataClient.api.glossary.listGlossaryTerms({
      after,
      fields,
      // 后端 glossary/glossaryFqn 参数为 FQN 前缀过滤（Gv1/Gv3），传 id 恒空
      glossaryFqn: glossary.fullyQualifiedName || glossary.name,
      limit: 1000,
      signal,
    });
    terms.push(...response.data);
    after = response.paging?.after;
    pages += 1;
  } while (after && pages < MAX_SAFE_PAGES);
  return terms;
}

function relationTargetId(relation: unknown) {
  if (!relation || typeof relation !== "object") {
    return undefined;
  }
  const record = relation as Record<string, unknown>;
  const term = record.term;
  if (term && typeof term === "object") {
    const id = (term as Record<string, unknown>).id;
    return typeof id === "string" ? id : undefined;
  }
  const id = record.id;
  return typeof id === "string" ? id : undefined;
}

function collectMissingRelatedTermIds(terms: GlossaryTerm[], loadedIds: Set<string>) {
  const missingIds = new Set<string>();
  for (const term of terms) {
    for (const relation of term.relatedTerms ?? []) {
      const id = relationTargetId(relation);
      if (id && !loadedIds.has(id)) {
        missingIds.add(id);
      }
    }
  }
  return missingIds;
}

function termIdentityKeys(term: GlossaryTerm | GlossaryTerm["parent"]) {
  if (!term) {
    return [];
  }
  return [term.id, term.fullyQualifiedName, term.name].filter((value): value is string =>
    Boolean(value)
  );
}

function relationReference(relation: unknown) {
  if (!relation || typeof relation !== "object") {
    return undefined;
  }
  const record = relation as Record<string, unknown>;
  return record.term && typeof record.term === "object"
    ? (record.term as GlossaryTerm["parent"])
    : (record as GlossaryTerm["parent"]);
}

export function scopeTermsToCurrentTerm(terms: GlossaryTerm[], entityId: string) {
  const termByKey = new Map<string, GlossaryTerm>();
  for (const term of terms) {
    for (const key of termIdentityKeys(term)) {
      termByKey.set(key, term);
    }
  }

  const seed = termByKey.get(entityId);
  if (!seed) {
    return [];
  }

  const hierarchy = new Set<GlossaryTerm>();
  const queue = [seed];
  while (queue.length) {
    const current = queue.shift();
    if (!current || hierarchy.has(current)) {
      continue;
    }
    hierarchy.add(current);

    for (const key of termIdentityKeys(current.parent)) {
      const parent = termByKey.get(key);
      if (parent && !hierarchy.has(parent)) {
        queue.push(parent);
      }
    }
    for (const childReference of current.children ?? []) {
      for (const key of termIdentityKeys(childReference)) {
        const child = termByKey.get(key);
        if (child && !hierarchy.has(child)) {
          queue.push(child);
        }
      }
    }

    const currentKeys = new Set(termIdentityKeys(current));
    for (const candidate of terms) {
      if (
        termIdentityKeys(candidate.parent).some((key) => currentKeys.has(key)) &&
        !hierarchy.has(candidate)
      ) {
        queue.push(candidate);
      }
    }
  }

  const scoped = new Set(hierarchy);
  for (const term of hierarchy) {
    for (const relation of term.relatedTerms ?? []) {
      const reference = relationReference(relation);
      for (const key of termIdentityKeys(reference)) {
        const related = termByKey.get(key);
        if (related) {
          scoped.add(related);
        }
      }
    }
  }
  return terms.filter((term) => scoped.has(term));
}

async function resolveRelatedTerms(terms: GlossaryTerm[], signal?: AbortSignal) {
  const batchSize = 100;
  const maxDepth = 5;
  const loadedIds = new Set(terms.map((term) => term.id).filter((id): id is string => Boolean(id)));
  const skippedIds = new Set<string>();

  for (let depth = 0; depth < maxDepth; depth += 1) {
    const missingIds = Array.from(collectMissingRelatedTermIds(terms, loadedIds)).filter(
      (id) => !skippedIds.has(id)
    );
    if (missingIds.length === 0) {
      return;
    }

    for (let index = 0; index < missingIds.length; index += batchSize) {
      const batch = missingIds.slice(index, index + batchSize);
      try {
        const fetched = await metadataClient.api.ontology.getGlossaryTermsByIds({
          fields: MODEL_TERM_FIELDS,
          ids: batch,
          signal,
        });
        for (const term of fetched) {
          if (term.id && !loadedIds.has(term.id)) {
            terms.push(term);
            loadedIds.add(term.id);
          }
        }
      } catch {
        for (const id of batch) {
          skippedIds.add(id);
        }
      }
    }
  }
}

async function fetchRdfGraphData(
  glossaryId: string,
  glossaries: Glossary[],
  signal?: AbortSignal
): Promise<{ graph: OntologyGraphData | null; source: OntologyDataSource }> {
  const nodes: Awaited<
    ReturnType<typeof metadataClient.api.ontology.getGlossaryTermGraph>
  >["nodes"] = [];
  const edges: NonNullable<
    Awaited<ReturnType<typeof metadataClient.api.ontology.getGlossaryTermGraph>>["edges"]
  > = [];
  let offset = 0;
  let source: string | undefined;

  for (let pages = 0; pages < 100; pages += 1) {
    const page = await metadataClient.api.ontology.getGlossaryTermGraph({
      glossaryId,
      includeIsolated: true,
      limit: 500,
      offset,
      signal,
    });
    if (!page.nodes.length) {
      break;
    }
    nodes.push(...page.nodes);
    edges.push(...(page.edges ?? []));
    source = source ?? page.source;
    if (page.nodes.length < 500) {
      break;
    }
    offset += 500;
  }

  const rdfData = { edges, nodes, source };
  if (!isRdfGraphLabelQualityUsable(rdfData)) {
    return { graph: null, source: "database" };
  }

  return {
    graph: convertRdfGraphToOntologyGraph(rdfData, glossaries),
    source: source === "database" ? "database" : "rdf",
  };
}

export function useOntologyExplorer(
  options: {
    entityId?: string;
    glossaryId?: string;
    scope?: OntologyScope;
    termGlossaryId?: string;
  } = {}
) {
  const scope = options.scope ?? "global";
  const abortController = ref<AbortController | null>(null);
  const assetAbortControllers = new Map<string, AbortController>();
  const loadedGlossaryIds = ref(new Set<string>());
  const expandedTermIds = ref(new Set<string>());
  const loadingTermIds = ref(new Set<string>());
  const assetLoadStates = ref<Record<string, AssetLoadState>>({});
  const nodePositions = ref<Record<string, { x: number; y: number }>>({});
  const pendingGlossaries = ref<Glossary[]>([]);
  const partialGlossary = ref<{
    afterCursor: string;
    glossary: Glossary;
  } | null>(null);
  const savedModelGraph = ref<OntologyGraphData | null>(null);
  const isInDataMode = ref(false);
  const filters = reactive<GraphFilters>(createDefaultFilters());
  const settings = reactive<GraphSettings>(createDefaultSettings());
  const explorationMode = ref<ExplorationMode>("model");
  const selectedNode = ref<OntologyNode | null>(null);
  const graphData = ref<OntologyGraphData | null>(null);
  const assetGraphData = ref<OntologyGraphData | null>(null);
  const glossaries = ref<Glossary[]>([]);
  const terms = ref<GlossaryTerm[]>([]);
  const relationTypes = ref<GlossaryTermRelationType[]>(awaitedRelationTypesFallback());
  const termAssetCounts = ref<Record<string, number>>({});
  const loading = ref(false);
  const loadingMore = ref(false);
  const error = ref<string | null>(null);
  const rdfEnabled = ref(false);
  const dataSource = ref<OntologyDataSource>("database");
  const loadedTermCount = ref(0);
  const totalTermCount = ref(0);
  const hasMoreTerms = ref(false);

  const derived = computed(() =>
    deriveOntologyGraph({
      assetGraphData: assetGraphData.value,
      dataSource: dataSource.value,
      explorationMode: explorationMode.value,
      filters,
      glossaries: glossaries.value,
      graphData: graphData.value,
      loadingTermIds: loadingTermIds.value,
      relationTypes: relationTypes.value,
      settings,
      termAssetCounts: termAssetCounts.value,
    })
  );

  function resetAbortController() {
    abortController.value?.abort();
    abortController.value = new AbortController();
    return abortController.value;
  }

  function cancelAssetRequests() {
    for (const controller of assetAbortControllers.values()) {
      controller.abort();
    }
    assetAbortControllers.clear();
  }

  function setFilters(next: Partial<GraphFilters>) {
    Object.assign(filters, next);
    if (next.viewMode === "crossGlossary") {
      filters.showCrossGlossaryOnly = true;
      filters.showIsolatedNodes = false;
    } else if (next.viewMode) {
      filters.showCrossGlossaryOnly = false;
      if (!("showIsolatedNodes" in next)) {
        filters.showIsolatedNodes = true;
      }
    }
  }

  function clearFilters() {
    Object.assign(filters, createDefaultFilters());
  }

  function setSettings(next: Partial<GraphSettings>) {
    Object.assign(settings, next);
  }

  async function loadRelationTypes(_signal?: AbortSignal) {
    try {
      const settings = await metadataClient.api.settings.getGlossaryTermRelationSettings();
      relationTypes.value = settings.relationTypes?.length
        ? settings.relationTypes
        : awaitedRelationTypesFallback();
    } catch (loadError) {
      if (!isAbortError(loadError)) {
        relationTypes.value = awaitedRelationTypesFallback();
      }
    }
  }

  async function loadRdfStatus(signal?: AbortSignal) {
    try {
      rdfEnabled.value = await metadataClient.api.ontology.checkRdfEnabled(signal);
    } catch {
      rdfEnabled.value = false;
    }
  }

  async function loadMetrics(signal?: AbortSignal) {
    try {
      const metrics = await metadataClient.api.ontology.listMetrics({
        fields: ["tags", "owners"],
        limit: 1000,
        signal,
      });
      graphData.value = mergeMetricsIntoGraph(graphData.value, metrics);
    } catch (loadError) {
      if (loadError instanceof ApiError && loadError.status === 404) {
        return;
      }
      if (!isAbortError(loadError)) {
        toast.warning("指标接口未接入，模型图将不显示指标关系");
      }
    }
  }

  async function rebuildDatabaseGraph() {
    graphData.value = buildGraphFromAllTerms(terms.value);
    dataSource.value = "database";
    await loadMetrics(abortController.value?.signal);
  }

  async function fetchTermsForGlossaryPage(
    glossary: Glossary,
    afterCursor?: string,
    fields: string[] = MODEL_TERM_FIELDS
  ) {
    const response = await metadataClient.api.glossary.listGlossaryTerms({
      after: afterCursor,
      fields,
      // 后端 glossary/glossaryFqn 参数为 FQN 前缀过滤（Gv1/Gv3），传 id 恒空
      glossaryFqn: glossary.fullyQualifiedName || glossary.name,
      limit: ONTOLOGY_TERMS_PAGE_SIZE,
      signal: abortController.value?.signal,
    });
    return {
      nextCursor: response.paging?.after,
      terms: response.data,
    };
  }

  async function loadNextTermPage(glossaryList?: Glossary[]) {
    if (glossaryList) {
      pendingGlossaries.value = glossaryList.filter((glossary) => glossary.id);
      partialGlossary.value = null;
    }

    const accumulated: GlossaryTerm[] = [];
    if (partialGlossary.value) {
      const { afterCursor, glossary } = partialGlossary.value;
      const result = await fetchTermsForGlossaryPage(glossary, afterCursor, MODEL_TERM_FIELDS);
      accumulated.push(...result.terms);
      partialGlossary.value = result.nextCursor
        ? { afterCursor: result.nextCursor, glossary }
        : null;
    }

    while (accumulated.length < ONTOLOGY_TERMS_PAGE_SIZE && pendingGlossaries.value.length > 0) {
      const glossary = pendingGlossaries.value.shift();
      if (!glossary) {
        continue;
      }
      const result = await fetchTermsForGlossaryPage(glossary, undefined, MODEL_TERM_FIELDS);
      accumulated.push(...result.terms);
      if (result.nextCursor) {
        partialGlossary.value = {
          afterCursor: result.nextCursor,
          glossary,
        };
        break;
      }
    }

    hasMoreTerms.value = pendingGlossaries.value.length > 0 || partialGlossary.value !== null;
    await resolveRelatedTerms(accumulated, abortController.value?.signal);
    return accumulated;
  }

  function updateLoadedGlossaryIds(nextTerms: GlossaryTerm[]) {
    const next = new Set(loadedGlossaryIds.value);
    for (const term of nextTerms) {
      const glossary = term.glossary;
      if (glossary && typeof glossary !== "string" && glossary.id) {
        next.add(glossary.id);
      }
    }
    loadedGlossaryIds.value = next;
  }

  function totalTermsFromGlossaries(glossaryList = glossaries.value) {
    return glossaryList.reduce((sum, glossary) => sum + (glossary.termCount ?? 0), 0);
  }

  async function loadInitial() {
    const controller = resetAbortController();
    cancelAssetRequests();
    loading.value = true;
    error.value = null;
    selectedNode.value = null;
    assetGraphData.value = null;
    expandedTermIds.value = new Set();
    loadingTermIds.value = new Set();
    assetLoadStates.value = {};
    loadedGlossaryIds.value = new Set();
    pendingGlossaries.value = [];
    partialGlossary.value = null;
    savedModelGraph.value = null;
    isInDataMode.value = false;

    try {
      const [glossaryList] = await Promise.all([
        fetchAllGlossaries(controller.signal),
        loadRelationTypes(controller.signal),
        loadRdfStatus(controller.signal),
      ]);
      glossaries.value = glossaryList;

      if (scope !== "global" && options.glossaryId && rdfEnabled.value) {
        const rdf = await fetchRdfGraphData(options.glossaryId, glossaryList, controller.signal);
        if (rdf.graph) {
          graphData.value = rdf.graph;
          dataSource.value = rdf.source;
          terms.value = [];
          loadedTermCount.value = rdf.graph.nodes.length;
          totalTermCount.value = rdf.graph.nodes.length;
          hasMoreTerms.value = false;
          return;
        }
      }

      if (scope !== "global") {
        const glossaryId = options.glossaryId ?? options.termGlossaryId;
        const glossary = glossaryList.find((item) => item.id === glossaryId);
        const glossaryTerms = glossary
          ? await fetchAllTermsForGlossary(glossary, controller.signal)
          : [];
        await resolveRelatedTerms(glossaryTerms, controller.signal);
        const scopedTerms =
          scope === "term" && options.entityId
            ? scopeTermsToCurrentTerm(glossaryTerms, options.entityId)
            : glossaryTerms;
        terms.value = scopedTerms;
        updateLoadedGlossaryIds(scopedTerms);
        loadedTermCount.value = scopedTerms.length;
        totalTermCount.value =
          scope === "term" ? scopedTerms.length : (glossary?.termCount ?? scopedTerms.length);
        hasMoreTerms.value = false;
        if (scope === "term" && scopedTerms.length === 0) {
          error.value = "当前术语不在所属术语表的图谱数据中";
        }
        await rebuildDatabaseGraph();
        return;
      }

      const firstTerms = await loadNextTermPage(glossaryList);
      terms.value = firstTerms;
      updateLoadedGlossaryIds(firstTerms);
      loadedTermCount.value = firstTerms.length;
      totalTermCount.value = totalTermsFromGlossaries(glossaryList);
      await rebuildDatabaseGraph();
    } catch (loadError) {
      if (!isAbortError(loadError)) {
        error.value = loadError instanceof Error ? loadError.message : "本体图谱加载失败";
        toast.error(error.value);
      }
    } finally {
      loading.value = false;
    }
  }

  async function loadMoreTerms() {
    if (loadingMore.value || !hasMoreTerms.value) {
      return;
    }
    loadingMore.value = true;
    try {
      const nextTerms = await loadNextTermPage();
      const existingIds = new Set(terms.value.map((term) => term.id));
      const uniqueTerms = nextTerms.filter((term) => term.id && !existingIds.has(term.id));
      terms.value = [...terms.value, ...uniqueTerms];
      updateLoadedGlossaryIds(uniqueTerms);
      loadedTermCount.value = terms.value.length;
      totalTermCount.value = totalTermsFromGlossaries();
      await rebuildDatabaseGraph();
    } catch (loadError) {
      if (!isAbortError(loadError)) {
        toast.error(loadError instanceof Error ? loadError.message : "加载更多术语失败");
      }
    } finally {
      loadingMore.value = false;
    }
  }

  async function ensureGlossariesLoaded(glossaryIds: string[]) {
    const missing = glossaryIds.filter((id) => !loadedGlossaryIds.value.has(id));
    if (missing.length === 0) {
      return;
    }
    const glossaryById = new Map(glossaries.value.map((glossary) => [glossary.id, glossary]));
    const fetched: GlossaryTerm[] = [];
    for (const glossaryId of missing) {
      const glossary = glossaryById.get(glossaryId);
      if (!glossary) {
        continue;
      }
      fetched.push(...(await fetchAllTermsForGlossary(glossary, abortController.value?.signal)));
      loadedGlossaryIds.value.add(glossaryId);
    }
    if (fetched.length) {
      await resolveRelatedTerms(fetched, abortController.value?.signal);
      const existingIds = new Set(terms.value.map((term) => term.id));
      terms.value = [
        ...terms.value,
        ...fetched.filter((term) => term.id && !existingIds.has(term.id)),
      ];
      updateLoadedGlossaryIds(fetched);
      loadedTermCount.value = terms.value.length;
      await rebuildDatabaseGraph();
    }
  }

  async function switchExplorationMode(mode: ExplorationMode) {
    explorationMode.value = mode;
    selectedNode.value = null;
    if (mode === "data") {
      if (!isInDataMode.value) {
        savedModelGraph.value = graphData.value;
        isInDataMode.value = true;
      }
      termAssetCounts.value = {};
    } else {
      assetGraphData.value = null;
      expandedTermIds.value = new Set();
      loadingTermIds.value = new Set();
      assetLoadStates.value = {};
      termAssetCounts.value = {};
      if (isInDataMode.value && savedModelGraph.value) {
        graphData.value = savedModelGraph.value;
      }
      savedModelGraph.value = null;
      isInDataMode.value = false;
    }
  }

  async function toggleTermAssets(term: OntologyNode, loadMore = false) {
    if (!isTermNode(term) || !term.fullyQualifiedName) {
      return;
    }
    if (expandedTermIds.value.has(term.id) && !loadMore) {
      expandedTermIds.value = new Set(
        Array.from(expandedTermIds.value).filter((id) => id !== term.id)
      );
      assetGraphData.value = assetGraphData.value
        ? {
            edges: assetGraphData.value.edges.filter((edge) => edge.to !== term.id),
            nodes: assetGraphData.value.nodes.filter(
              (node) => !node.id.startsWith(`${term.id}::asset::`)
            ),
          }
        : null;
      return;
    }

    const currentState = assetLoadStates.value[term.id] ?? {
      from: 0,
      loaded: 0,
      total: term.assetCount ?? 0,
    };
    const controller = new AbortController();
    assetAbortControllers.set(term.id, controller);
    loadingTermIds.value = new Set([...loadingTermIds.value, term.id]);
    try {
      const result = await metadataClient.api.ontology.searchAssetsByTerm({
        from: loadMore ? currentState.from : 0,
        signal: controller.signal,
        size: DATA_MODE_ASSET_LOAD_PAGE_SIZE,
        termFqn: term.fullyQualifiedName,
      });
      const nextGraph = buildAssetGraphForTerm(term, result.items);
      assetGraphData.value = mergeGraphData(
        loadMore ? assetGraphData.value : removeTermAssetGraph(term.id),
        nextGraph
      );
      expandedTermIds.value = new Set([...expandedTermIds.value, term.id]);
      assetLoadStates.value = {
        ...assetLoadStates.value,
        [term.id]: {
          from: currentState.from + result.items.length,
          loaded: currentState.loaded + result.items.length,
          total: result.total,
        },
      };
    } catch (loadError) {
      if (!isAbortError(loadError)) {
        toast.error(loadError instanceof Error ? loadError.message : "资产节点加载失败");
      }
    } finally {
      assetAbortControllers.delete(term.id);
      loadingTermIds.value = new Set(
        Array.from(loadingTermIds.value).filter((id) => id !== term.id)
      );
    }
  }

  function removeTermAssetGraph(termId: string): OntologyGraphData | null {
    return assetGraphData.value
      ? {
          edges: assetGraphData.value.edges.filter((edge) => edge.to !== termId),
          nodes: assetGraphData.value.nodes.filter(
            (node) => !node.id.startsWith(`${termId}::asset::`)
          ),
        }
      : null;
  }

  function updateNodeData(node: OntologyNode, updatedTerm: GlossaryTerm) {
    const matchIds = new Set(
      [node.id, node.termId, updatedTerm.id].filter((value): value is string => Boolean(value))
    );
    const matchFqns = new Set(
      [node.fullyQualifiedName, updatedTerm.fullyQualifiedName].filter((value): value is string =>
        Boolean(value)
      )
    );
    const nextLabel = updatedTerm.displayName || updatedTerm.name || node.label;

    function matches(candidate: OntologyNode) {
      return (
        matchIds.has(candidate.id) ||
        Boolean(candidate.termId && matchIds.has(candidate.termId)) ||
        Boolean(candidate.fullyQualifiedName && matchFqns.has(candidate.fullyQualifiedName))
      );
    }

    function applyToNode(candidate: OntologyNode): OntologyNode {
      if (!matches(candidate)) {
        return candidate;
      }

      return {
        ...candidate,
        description: updatedTerm.description,
        fullyQualifiedName: updatedTerm.fullyQualifiedName ?? candidate.fullyQualifiedName,
        label: nextLabel,
        originalLabel: nextLabel,
        owners: updatedTerm.owners,
        searchSource: {
          ...candidate.searchSource,
          ...(updatedTerm as unknown as Record<string, unknown>),
        },
      };
    }

    function applyToGraph(current: OntologyGraphData | null): OntologyGraphData | null {
      return current ? { ...current, nodes: current.nodes.map(applyToNode) } : current;
    }

    terms.value = terms.value.map((term) => {
      const sameId = Boolean(updatedTerm.id && term.id === updatedTerm.id);
      const sameFqn = Boolean(
        updatedTerm.fullyQualifiedName && term.fullyQualifiedName === updatedTerm.fullyQualifiedName
      );

      return sameId || sameFqn ? { ...term, ...updatedTerm } : term;
    });
    graphData.value = applyToGraph(graphData.value);
    assetGraphData.value = applyToGraph(assetGraphData.value);
    if (savedModelGraph.value) {
      savedModelGraph.value = applyToGraph(savedModelGraph.value);
    }
    selectedNode.value = selectedNode.value ? applyToNode(selectedNode.value) : selectedNode.value;
  }

  function selectNode(node: OntologyNode | null) {
    selectedNode.value = node;
  }

  watch(
    () => [...filters.glossaryIds],
    (ids) => {
      if (explorationMode.value === "data" && scope === "global") {
        switchExplorationMode("data").catch((loadError) => {
          if (!isAbortError(loadError)) {
            toast.error(loadError instanceof Error ? loadError.message : "数据视图刷新失败");
          }
        });
        return;
      }
      ensureGlossariesLoaded(ids).catch((loadError) => {
        if (!isAbortError(loadError)) {
          toast.error(loadError instanceof Error ? loadError.message : "术语表筛选数据补拉失败");
        }
      });
    }
  );

  watch(
    () => filters.viewMode,
    (viewMode) => {
      if (viewMode === "hierarchy") {
        explorationMode.value = "hierarchy";
      } else if (explorationMode.value === "hierarchy") {
        explorationMode.value = "model";
      }
    }
  );

  onBeforeUnmount(() => {
    abortController.value?.abort();
    cancelAssetRequests();
  });

  return {
    assetGraphData,
    assetLoadStates,
    clearFilters,
    dataSource,
    derived,
    error,
    expandedTermIds,
    explorationMode,
    filters,
    glossaries,
    graphData,
    hasMoreTerms,
    loadedTermCount,
    loadInitial,
    loading,
    loadingMore,
    loadMoreTerms,
    nodePositions,
    rdfEnabled,
    refresh: loadInitial,
    relationTypes,
    selectedNode,
    selectNode,
    setFilters,
    setSettings,
    settings,
    switchExplorationMode,
    termAssetCounts,
    toggleTermAssets,
    totalTermCount,
    updateNodeData,
  };
}

function awaitedRelationTypesFallback(): GlossaryTermRelationType[] {
  return [
    {
      category: RelationCategory.Associative,
      description: "General associative relationship",
      displayName: "Related To",
      isSymmetric: true,
      name: "relatedTo",
    },
    {
      category: RelationCategory.Hierarchical,
      description: "Parent-child glossary term relationship",
      displayName: "Parent Of",
      name: "parentOf",
    },
  ];
}
