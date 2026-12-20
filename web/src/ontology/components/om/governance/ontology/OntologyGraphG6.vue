<script lang="ts" setup>
import {
  CanvasEvent,
  EdgeEvent,
  Graph,
  type GraphData,
  GraphEvent,
  type GraphOptions,
  NodeEvent,
  RectCombo,
  type RectComboStyleProps,
  register,
} from "@antv/g6";
import { useResizeObserver } from "@vueuse/core";
import {
  computed,
  markRaw,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  shallowRef,
  watch,
} from "vue";
import { toast } from "vue-sonner";

import type { GlossaryTermRelationType } from "@/ontology/api/om";
import {
  ASSET_NODE_TYPE,
  DEFAULT_ZOOM,
  FIT_VIEW_MAX_ZOOM,
  MAX_ZOOM,
  METRIC_NODE_TYPE,
  MIN_ZOOM,
  RELATION_COLORS,
} from "./constants";
import type {
  ExplorationMode,
  GraphSettings,
  HierarchyComboInfo,
  OntologyEdge,
  OntologyGraphData,
  OntologyNode,
} from "./types";
import { type MergedOntologyEdge, mergeOntologyEdges } from "./utils/graph-edge-merge";
import { ontologyEdgeKey } from "./utils/graph-search-highlight";

const props = defineProps<{
  data: OntologyGraphData;
  explorationMode: ExplorationMode;
  glossaryColorMap: Record<string, string>;
  hierarchyCombos?: HierarchyComboInfo[];
  loading?: boolean;
  nodePositions?: Record<string, { x: number; y: number }>;
  relationTypes?: GlossaryTermRelationType[];
  selectedNodeId?: string | null;
  settings: GraphSettings;
}>();

const emit = defineEmits<{
  edgeClick: [edge: OntologyEdge | null];
  nodeClick: [node: OntologyNode, meta?: { loadMore?: boolean }];
  nodeDoubleClick: [node: OntologyNode];
  paneClick: [];
  positionsReady: [positions: Record<string, { x: number; y: number }>];
}>();

const containerRef = ref<HTMLDivElement | null>(null);
const graphRef = shallowRef<Graph | null>(null);
const clickedEdgeId = ref<string | null>(null);
const graphBounds = ref<{ maxY: number } | null>(null);
const suppressEdgeCheck = ref(false);
let suppressEdgeCheckTimer: ReturnType<typeof setTimeout> | null = null;
let lastLayoutKey = "";
let renderQueue: Promise<void> = Promise.resolve();
let unmounted = false;

const MODEL_NODE_HEIGHT = 36;
const MODEL_NODE_MIN_WIDTH = 72;
const MODEL_NODE_MAX_WIDTH = 560;
const MODEL_NODE_CHAR_WIDTH = 9;
const MODEL_NODE_HORIZONTAL_PADDING = 40;
const NODE_BORDER_COLOR = "#D5D9EB";
const NODE_FILL_DEFAULT = "#ffffff";
const NODE_LABEL_FILL = "#000000";
const NODE_SELECTED_STROKE = "#fc3d4e";
const NODE_SELECTED_HALO_FILL = "rgba(21, 112, 239, 0.06)";
const NODE_SELECTED_HALO_LINE_WIDTH = 8;
const DATA_TERM_SIZE = 30;
const DATA_ASSET_SIZE = 20;
const DATA_TERM_H_SPACING = 480;
const DATA_TERM_V_SPACING = 160;
const DATA_ASSET_RING_FIRST_RADIUS = 140;
const DATA_ASSET_RING_GAP = 142;
const DATA_ASSET_ARC_SPACING = 150;
const COMBO_HEADER_HEIGHT = 34;
const COMBO_INTERIOR_PADDING_TOP = COMBO_HEADER_HEIGHT + 10;
const COMBO_INTERIOR_PADDING_SIDES = 12;
const COMBO_LABEL_PADDING_LEFT = 13;
const COMBO_LINE_WIDTH = 0.8;
const COMBO_RADIUS = 10;
const ONTOLOGY_COMBO_TYPE = "ontology-rect-combo";
const DIMMED_NODE_OPACITY = 0.35;
const DIMMED_EDGE_OPACITY = 0.25;
const EDGE_LINE_APPEND_WIDTH = 12;
const EDGE_LINE_WIDTH_DEFAULT = 1.5;
const EDGE_LINE_WIDTH_HIGHLIGHTED = 2.5;
const DATA_MODE_ASSET_LOAD_PAGE_SIZE = 1000;
const GRAPH_FIT_PADDING: [number, number, number, number] = [48, 48, 48, 48];

const RELATION_BACKGROUNDS: Record<string, string> = {
  broader: "#ecfdf3",
  calculatedFrom: "#f4f3ff",
  childOf: "#fff1f3",
  componentOf: "#f0f9ff",
  composedOf: "#f0f9ff",
  containedIn: "#f0f9ff",
  contains: "#f0f9ff",
  dependsOn: "#fef3f2",
  derivedFrom: "#fff4ed",
  hasA: "#f0f9ff",
  hasGlossaryTerm: "#f0fdf9",
  hasPart: "#fff7f8",
  instanceOf: "#ecfdf3",
  isA: "#ecfdf3",
  managedBy: "#fff1f3",
  manages: "#fff1f3",
  metricFor: "#f0f9ff",
  narrower: "#f8f9fc",
  ownedBy: "#f4f3ff",
  owns: "#f4f3ff",
  parentOf: "#fff1f3",
  partOf: "#f0f9ff",
  related: "#fff1f3",
  relatedTo: "#fff1f3",
  seeAlso: "#fdf2fa",
  synonym: "#fef3f2",
  typeOf: "#ecfdf3",
  usedBy: "#fffaeb",
  usedToCalculate: "#fdf4ff",
};

interface OntologyComboStyleProps extends RectComboStyleProps {
  headerFill?: string;
  headerHeight?: number;
  headerLabelPaddingLeft?: number;
  headerRadius?: number;
}

class OntologyRectCombo extends RectCombo {
  protected getKeyStyle(attributes: Required<RectComboStyleProps>) {
    const style = { ...super.getKeyStyle(attributes) };
    const customStyle = style as Record<string, unknown>;
    delete customStyle.headerFill;
    delete customStyle.headerHeight;
    delete customStyle.headerLabelPaddingLeft;
    delete customStyle.headerRadius;
    return style;
  }

  protected drawKeyShape(
    attributes: Required<RectComboStyleProps>,
    container: NonNullable<Parameters<RectCombo["render"]>[1]>
  ) {
    const keyShape = super.drawKeyShape(attributes, container);
    this.drawHeaderShape(attributes as Required<OntologyComboStyleProps>, container);
    return keyShape;
  }

  protected getLabelStyle(attributes: Required<RectComboStyleProps>) {
    const style = super.getLabelStyle(attributes);
    if (!style) {
      return false;
    }

    const comboAttributes = attributes as Required<OntologyComboStyleProps>;
    const [rawWidth = 0, rawHeight = 0] = this.getKeySize(attributes);
    const width = Number(rawWidth);
    const height = Number(rawHeight);
    const headerHeight = Math.min(
      Number(comboAttributes.headerHeight ?? COMBO_HEADER_HEIGHT),
      height
    );
    const paddingLeft = Number(comboAttributes.headerLabelPaddingLeft ?? COMBO_LABEL_PADDING_LEFT);

    return {
      ...style,
      textAlign: "left" as const,
      textBaseline: "middle" as const,
      transform: [["translate", -width / 2 + paddingLeft, -height / 2 + headerHeight / 2]] as [
        ["translate", number, number],
      ],
      wordWrapWidth: Math.max(width - paddingLeft * 2, 80),
    };
  }

  private drawHeaderShape(
    attributes: Required<OntologyComboStyleProps>,
    container: NonNullable<Parameters<RectCombo["render"]>[1]>
  ) {
    const upsertHeader = (
      className: string,
      ctor: string,
      style: Record<string, unknown> | false,
      container: NonNullable<Parameters<RectCombo["render"]>[1]>
    ) =>
      (
        this.upsert as unknown as (
          className: string,
          ctor: string,
          style: Record<string, unknown> | false,
          container: NonNullable<Parameters<RectCombo["render"]>[1]>
        ) => unknown
      ).call(this, className, ctor, style, container);

    if (attributes.collapsed) {
      upsertHeader("header", "rect", false, container);
      upsertHeader("border", "rect", false, container);
      return;
    }

    const [rawWidth = 0, rawHeight = 0] = this.getKeySize(attributes);
    const width = Number(rawWidth);
    const height = Number(rawHeight);
    const lineWidth = Math.max(Number(attributes.lineWidth ?? COMBO_LINE_WIDTH), 0);
    const headerHeight = Math.min(Number(attributes.headerHeight ?? COMBO_HEADER_HEIGHT), height);
    const radius = Number(attributes.headerRadius ?? COMBO_RADIUS);

    upsertHeader(
      "header",
      "rect",
      {
        fill: attributes.headerFill,
        height: headerHeight,
        lineWidth: 0,
        pointerEvents: "none",
        radius: [radius, radius, 0, 0],
        width,
        x: -width / 2,
        y: -height / 2,
        zIndex: 1,
      },
      container
    );
    upsertHeader(
      "border",
      "rect",
      {
        fill: "transparent",
        height,
        lineWidth,
        pointerEvents: "none",
        radius,
        stroke: attributes.stroke,
        width,
        x: -width / 2,
        y: -height / 2,
        zIndex: 2,
      },
      container
    );
  }
}

register("combo", ONTOLOGY_COMBO_TYPE, OntologyRectCombo);

const nodeById = computed(() => new Map(props.data.nodes.map((node) => [node.id, node])));
const edgeById = computed(
  () => new Map(props.data.edges.map((edge) => [ontologyEdgeKey(edge), edge]))
);

function formatRelationLabel(relationType: string) {
  return relationType
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .trim()
    .toUpperCase();
}

function estimateNodeWidth(label: string) {
  return Math.min(
    MODEL_NODE_MAX_WIDTH,
    Math.max(
      MODEL_NODE_MIN_WIDTH,
      label.length * MODEL_NODE_CHAR_WIDTH + MODEL_NODE_HORIZONTAL_PADDING
    )
  );
}

function truncateToWidth(label: string, width: number, charWidth = MODEL_NODE_CHAR_WIDTH) {
  const maxChars = Math.max(4, Math.floor((width - MODEL_NODE_HORIZONTAL_PADDING) / charWidth));
  return label.length > maxChars ? `${label.slice(0, maxChars - 3)}...` : label;
}

function relationColor(edge: Pick<OntologyEdge, "relationType">) {
  const configured = props.relationTypes?.find(
    (relationType) => relationType.name === edge.relationType
  );
  return configured?.color ?? RELATION_COLORS[edge.relationType] ?? "#535862";
}

function nodeColor(node: OntologyNode) {
  if (node.type === ASSET_NODE_TYPE) {
    return "#107569";
  }
  if (node.type === METRIC_NODE_TYPE) {
    return "#026aa2";
  }
  return node.glossaryId ? (props.glossaryColorMap[node.glossaryId] ?? "#3062d4") : "#3062d4";
}

function isTermNode(node: OntologyNode) {
  return node.type === "glossaryTerm" || node.type === "glossaryTermIsolated";
}

function isAssetNode(node: OntologyNode) {
  return node.type === ASSET_NODE_TYPE || node.type === METRIC_NODE_TYPE;
}

function selectedNodeIds() {
  if (!props.selectedNodeId) {
    return new Set<string>();
  }
  if (props.explorationMode !== "hierarchy") {
    return new Set([props.selectedNodeId]);
  }
  return new Set(
    props.data.nodes
      .filter((node) => node.id === props.selectedNodeId || node.termId === props.selectedNodeId)
      .map((node) => node.id)
  );
}

function neighborNodeIds(mergedEdges: MergedOntologyEdge[]) {
  const selectedIds = selectedNodeIds();
  const neighbors = new Set<string>();
  for (const edge of mergedEdges) {
    if (selectedIds.has(edge.from)) {
      neighbors.add(edge.to);
    }
    if (selectedIds.has(edge.to)) {
      neighbors.add(edge.from);
    }
  }
  return neighbors;
}

function circularPosition(index: number, total: number) {
  const radius = Math.max(180, Math.min(900, total * 22));
  const angle = (index / Math.max(total, 1)) * Math.PI * 2 - Math.PI / 2;
  return {
    x: Math.cos(angle) * radius,
    y: Math.sin(angle) * radius,
  };
}

function macroColumnCount(groupCount: number) {
  if (groupCount <= 1) {
    return 1;
  }
  if (groupCount <= 4) {
    return 2;
  }
  return Math.ceil(Math.sqrt(groupCount));
}

function computeTermPositions(nodes: OntologyNode[]) {
  const byGlossary = new Map<string, OntologyNode[]>();
  for (const node of nodes) {
    const key = node.glossaryId ?? "__ungrouped__";
    const group = byGlossary.get(key) ?? [];
    group.push(node);
    byGlossary.set(key, group);
  }

  const positions: Record<string, { x: number; y: number }> = {};
  const groups = Array.from(byGlossary.values());
  if (props.settings.layout === "circular") {
    const macroCols = Math.max(1, Math.ceil(Math.sqrt(groups.length * 2)));
    const comboPadding = 12;
    const outerGap = 340;
    const boxes = groups.map((group) => {
      const count = group.length;
      const radius = count <= 1 ? 0 : Math.min(480, Math.max(100, (count * 280) / (2 * Math.PI)));
      const width = (radius === 0 ? 120 : radius * 2 + 120) + comboPadding * 2;
      const height =
        (radius === 0 ? MODEL_NODE_HEIGHT : radius * 2 + MODEL_NODE_HEIGHT) +
        COMBO_HEADER_HEIGHT +
        comboPadding * 2;
      return { group, height, radius, width };
    });
    const rowMaxHeights = new Array(Math.ceil(boxes.length / macroCols))
      .fill(0)
      .map((_, rowIndex) =>
        Math.max(
          ...boxes
            .filter((_, index) => Math.floor(index / macroCols) === rowIndex)
            .map((box) => box.height),
          0
        )
      );
    const rowOrigins: number[] = [];
    for (let index = 0; index < rowMaxHeights.length; index += 1) {
      rowOrigins[index] =
        index === 0 ? 0 : (rowOrigins[index - 1] ?? 0) + (rowMaxHeights[index - 1] ?? 0) + outerGap;
    }
    const maxBoxWidth = Math.max(...boxes.map((box) => box.width), 120);
    boxes.forEach((box, groupIndex) => {
      const macroCol = groupIndex % macroCols;
      const macroRow = Math.floor(groupIndex / macroCols);
      const originX = macroCol * (maxBoxWidth + outerGap) + comboPadding;
      const originY = (rowOrigins[macroRow] ?? 0) + comboPadding;
      const centerX = originX + box.width / 2;
      const centerY = originY + COMBO_HEADER_HEIGHT + box.radius + MODEL_NODE_HEIGHT / 2;
      box.group.forEach((node, index) => {
        const angle =
          box.group.length <= 1 ? 0 : (Math.PI * 2 * index) / box.group.length - Math.PI / 2;
        positions[node.id] = {
          x: centerX + (box.group.length <= 1 ? 0 : box.radius * Math.cos(angle)),
          y: centerY + (box.group.length <= 1 ? 0 : box.radius * Math.sin(angle)),
        };
      });
    });
    return positions;
  }

  const macroCols = macroColumnCount(groups.length);
  groups.forEach((group, groupIndex) => {
    const macroCol = groupIndex % macroCols;
    const macroRow = Math.floor(groupIndex / macroCols);
    const cols = Math.max(1, Math.ceil(Math.sqrt(group.length)));
    group.forEach((node, index) => {
      const col = index % cols;
      const row = Math.floor(index / cols);
      positions[node.id] = {
        x: macroCol * 980 + col * DATA_TERM_H_SPACING,
        y: macroRow * 620 + row * DATA_TERM_V_SPACING + COMBO_HEADER_HEIGHT,
      };
    });
  });
  return positions;
}

function computeAssetRingPositions(termX: number, termY: number, assetIds: string[]) {
  const positions: Record<string, { x: number; y: number }> = {};
  let placed = 0;
  let ringIndex = 0;

  while (placed < assetIds.length) {
    const radius = DATA_ASSET_RING_FIRST_RADIUS + ringIndex * DATA_ASSET_RING_GAP;
    const capacity = Math.max(1, Math.floor((radius * 2 * Math.PI) / DATA_ASSET_ARC_SPACING));
    const toPlace = Math.min(capacity, assetIds.length - placed);
    for (let index = 0; index < toPlace; index += 1) {
      const assetId = assetIds[placed + index];
      if (!assetId) {
        continue;
      }
      const angle = toPlace === 1 ? -Math.PI / 2 : -Math.PI / 2 + (Math.PI * 2 * index) / toPlace;
      positions[assetId] = {
        x: termX + Math.cos(angle) * radius,
        y: termY + Math.sin(angle) * radius,
      };
    }
    placed += toPlace;
    ringIndex += 1;
  }

  return positions;
}

function computeAssetPositions(
  termPositions: Record<string, { x: number; y: number }>,
  mergedEdges: MergedOntologyEdge[],
  termIds: Set<string>,
  assetIds: Set<string>
) {
  const assetByTerm = new Map<string, string[]>();
  for (const edge of mergedEdges) {
    const termId = termIds.has(edge.from) ? edge.from : termIds.has(edge.to) ? edge.to : undefined;
    const assetId = assetIds.has(edge.from)
      ? edge.from
      : assetIds.has(edge.to)
        ? edge.to
        : undefined;
    if (!termId || !assetId) {
      continue;
    }
    const list = assetByTerm.get(termId) ?? [];
    list.push(assetId);
    assetByTerm.set(termId, list);
  }

  const positions: Record<string, { x: number; y: number }> = {};
  for (const [termId, assets] of assetByTerm) {
    const termPosition = termPositions[termId];
    if (!termPosition) {
      continue;
    }
    Object.assign(positions, computeAssetRingPositions(termPosition.x, termPosition.y, assets));
  }
  return positions;
}

function edgeKey(edge: Pick<MergedOntologyEdge, "from" | "relationType" | "to">) {
  return `${edge.from}::${edge.to}::${edge.relationType}`;
}

function relationLabel(edge: MergedOntologyEdge) {
  return edge.inverseRelationType
    ? `${formatRelationLabel(edge.relationType)} / ${formatRelationLabel(edge.inverseRelationType)}`
    : formatRelationLabel(edge.relationType);
}

function comboHeaderFill(stroke: string) {
  const hex = stroke.match(/^#([0-9a-f]{6})$/i)?.[1];
  if (!hex) {
    return "#f8fafc";
  }
  const rgb = [
    parseInt(hex.slice(0, 2), 16),
    parseInt(hex.slice(2, 4), 16),
    parseInt(hex.slice(4, 6), 16),
  ];
  return `rgba(${rgb.join(", ")}, 0.2)`;
}

function comboStyle(label: string, color: string) {
  return {
    collapsed: false,
    fill: NODE_FILL_DEFAULT,
    headerFill: comboHeaderFill(color),
    headerHeight: COMBO_HEADER_HEIGHT,
    headerLabelPaddingLeft: COMBO_LABEL_PADDING_LEFT,
    headerRadius: COMBO_RADIUS,
    labelBackground: false,
    labelFill: color,
    labelFontSize: 12,
    labelFontWeight: 600,
    labelOffsetX: 0,
    labelOffsetY: 0,
    labelPlacement: "center",
    labelText: label,
    labelTextAlign: "left",
    labelZIndex: 3,
    lineWidth: COMBO_LINE_WIDTH,
    padding: [
      COMBO_INTERIOR_PADDING_TOP,
      COMBO_INTERIOR_PADDING_SIDES,
      COMBO_INTERIOR_PADDING_SIDES,
      COMBO_INTERIOR_PADDING_SIDES,
    ],
    radius: COMBO_RADIUS,
    stroke: color,
    zIndex: 0,
  };
}

function toGraphData(ignoreSavedPositions = false): GraphData {
  const mergedEdges = mergeOntologyEdges(props.data.edges, props.relationTypes);
  const selectedIds = selectedNodeIds();
  const neighborIds = neighborNodeIds(mergedEdges);
  const termNodes = props.data.nodes.filter((node) => !isAssetNode(node));
  const termIds = new Set(termNodes.map((node) => node.id));
  const assetIds = new Set(props.data.nodes.filter(isAssetNode).map((node) => node.id));
  const termPositions = props.explorationMode === "data" ? computeTermPositions(termNodes) : {};
  const assetPositions =
    props.explorationMode === "data"
      ? computeAssetPositions(termPositions, mergedEdges, termIds, assetIds)
      : {};
  const combos =
    props.explorationMode === "hierarchy"
      ? (props.hierarchyCombos ?? []).map((combo) => {
          const color = props.glossaryColorMap[combo.glossaryId] ?? "#94a3b8";
          return {
            data: { color, glossaryName: combo.label },
            id: combo.id,
            style: comboStyle(combo.label, color),
          };
        })
      : props.explorationMode === "data"
        ? []
        : props.data.nodes
            .filter((node) => node.glossaryId && !isAssetNode(node))
            .reduce<
              Array<{
                data: Record<string, unknown>;
                id: string;
                style: Record<string, unknown>;
              }>
            >((acc, node) => {
              const id = `glossary-combo-${node.glossaryId}`;
              if (!acc.some((combo) => combo.id === id)) {
                const color = props.glossaryColorMap[node.glossaryId ?? ""] ?? "#94a3b8";
                acc.push({
                  data: { color, glossaryName: node.group ?? "Glossary" },
                  id,
                  style: comboStyle(node.group ?? "Glossary", color),
                });
              }
              return acc;
            }, []);

  const comboIds = new Set(combos.map((combo) => combo.id));

  const edges = mergedEdges.map((edge) => {
    const id = edgeKey(edge);
    const color = relationColor(edge);
    const fromType = nodeById.value.get(edge.from)?.type;
    const toType = nodeById.value.get(edge.to)?.type;
    const isAssetEdge =
      fromType === ASSET_NODE_TYPE ||
      fromType === METRIC_NODE_TYPE ||
      toType === ASSET_NODE_TYPE ||
      toType === METRIC_NODE_TYPE;
    const highlighted =
      selectedIds.has(edge.from) || selectedIds.has(edge.to) || clickedEdgeId.value === id;
    const dimmed =
      Boolean(props.selectedNodeId) &&
      !highlighted &&
      !neighborIds.has(edge.from) &&
      !neighborIds.has(edge.to);
    const label = relationLabel(edge);
    return {
      data: { ontologyEdge: edge },
      id,
      source: edge.from,
      style: {
        endArrow: !(props.explorationMode === "data" && isAssetEdge),
        label: props.settings.showEdgeLabels && !isAssetEdge,
        labelAutoRotate: false,
        labelBackground: Boolean(props.settings.showEdgeLabels && !isAssetEdge),
        labelBackgroundFill: RELATION_BACKGROUNDS[edge.relationType] ?? "#fafafa",
        labelBackgroundLineWidth: 0,
        labelBackgroundOpacity: 1,
        labelBackgroundRadius: 6,
        labelFill: color,
        labelFontFamily: "Inter",
        labelFontSize: 12,
        labelFontWeight: 700,
        labelMaxWidth: 120,
        labelPadding: [4, 8, 4, 8],
        labelPosition: "center",
        labelText:
          props.settings.showEdgeLabels && !isAssetEdge
            ? label
            : clickedEdgeId.value === id
              ? label
              : "",
        lineAppendWidth: EDGE_LINE_APPEND_WIDTH,
        lineWidth: highlighted ? EDGE_LINE_WIDTH_HIGHLIGHTED : EDGE_LINE_WIDTH_DEFAULT,
        opacity: dimmed ? DIMMED_EDGE_OPACITY : 1,
        stroke: color,
        zIndex: 1,
      },
      target: edge.to,
    };
  });
  const nodes = props.data.nodes.map((node, index) => {
    const color = nodeColor(node);
    const savedPosition = ignoreSavedPositions ? undefined : props.nodePositions?.[node.id];
    const generatedPosition =
      props.explorationMode === "data"
        ? (termPositions[node.id] ?? assetPositions[node.id])
        : props.settings.layout === "circular"
          ? circularPosition(index, props.data.nodes.length)
          : undefined;
    const position = savedPosition ?? generatedPosition;
    const dataTerm = props.explorationMode === "data" && isTermNode(node);
    const assetNode = isAssetNode(node);
    const rawLabel = node.originalLabel ?? node.label;
    const modelNodeWidth = estimateNodeWidth(rawLabel);
    const combo =
      props.explorationMode === "hierarchy"
        ? `hierarchy-combo-${node.glossaryId}`
        : props.explorationMode !== "data" && node.glossaryId
          ? `glossary-combo-${node.glossaryId}`
          : undefined;
    const selected =
      selectedIds.has(node.id) ||
      (props.explorationMode === "hierarchy" &&
        Boolean(node.termId && node.termId === props.selectedNodeId));
    const dimmed = Boolean(props.selectedNodeId) && !selected && !neighborIds.has(node.id);
    const assetCount = node.assetCount ?? 0;
    const loadedAssetCount = node.loadedAssetCount ?? 0;
    const remainingAssetCount = Math.max(assetCount - loadedAssetCount, 0);
    const assetsExpanded = loadedAssetCount > 0;
    const showLoadMore =
      assetsExpanded && assetCount > DATA_MODE_ASSET_LOAD_PAGE_SIZE && remainingAssetCount > 0;
    const assetBadgeText = node.isLoadingAssets ? "..." : assetsExpanded ? "-" : `+${assetCount}`;

    if (dataTerm) {
      const badgeWidth = Math.max(28, 12 + assetBadgeText.length * 7);
      return {
        data: { ontologyNode: node },
        id: node.id,
        style: {
          badge: assetCount > 0 || node.isLoadingAssets,
          badges:
            assetCount > 0 || node.isLoadingAssets
              ? [
                  {
                    background: true,
                    backgroundFill: NODE_LABEL_FILL,
                    backgroundHeight: 28,
                    backgroundRadius: 14,
                    backgroundStroke: "none",
                    backgroundWidth: badgeWidth,
                    className: "badge-data-mode-asset-count",
                    fill: NODE_FILL_DEFAULT,
                    fontSize: 12,
                    fontWeight: 700,
                    offsetX: 8,
                    offsetY: -8,
                    padding: [5, 7, 5, 7],
                    placement: "top-right",
                    text: assetBadgeText,
                    textAlign: "center",
                  },
                  ...(showLoadMore
                    ? [
                        {
                          background: true,
                          backgroundFill: "#155eef",
                          backgroundHeight: 24,
                          backgroundRadius: 6,
                          backgroundStroke: "none",
                          backgroundWidth: 96,
                          className: "badge-data-mode-load-more",
                          fill: NODE_FILL_DEFAULT,
                          fontSize: 11,
                          fontWeight: 600,
                          offsetX: -48,
                          offsetY: 0,
                          padding: [4, 4, 4, 4],
                          placement: "top-left",
                          text: `Load ${remainingAssetCount} more`,
                          textAlign: "center",
                        },
                      ]
                    : []),
                ]
              : undefined,
          fill: color,
          halo: true,
          haloFill: selected ? NODE_SELECTED_HALO_FILL : "rgba(255,255,255,0)",
          haloFillOpacity: selected ? 1 : 0,
          haloLineWidth: selected ? NODE_SELECTED_HALO_LINE_WIDTH : 5,
          haloStroke: NODE_FILL_DEFAULT,
          haloStrokeOpacity: 0.72,
          labelBackground: true,
          labelBackgroundFill: color,
          labelBackgroundLineWidth: 2,
          labelBackgroundOpacity: 1,
          labelBackgroundRadius: 6,
          labelBackgroundStroke: NODE_FILL_DEFAULT,
          labelFill: NODE_FILL_DEFAULT,
          labelFontSize: 14,
          labelFontWeight: 600,
          labelOffsetY: 20,
          labelPadding: [8, 8, 8, 8],
          labelPlacement: "bottom",
          labelText: truncateToWidth(rawLabel, 220),
          lineWidth: selected ? 2.5 : 2,
          opacity: 1,
          shadowBlur: 16,
          shadowColor: "rgba(241, 245, 249, 0.92)",
          shadowOffsetY: 5,
          size: [DATA_TERM_SIZE, DATA_TERM_SIZE],
          stroke: selected ? NODE_SELECTED_STROKE : NODE_FILL_DEFAULT,
          zIndex: 2,
          ...(position ?? {}),
        },
        type: "circle",
      };
    }

    if (assetNode) {
      const entityType = node.entityRef?.type
        ? String(node.entityRef.type).replace(/([a-z])([A-Z])/g, "$1 $2")
        : undefined;
      const label = entityType ? `${rawLabel}  ${entityType}` : rawLabel;
      return {
        data: { ontologyNode: node },
        id: node.id,
        style: {
          fill: NODE_FILL_DEFAULT,
          labelBackground: true,
          labelBackgroundFill: NODE_FILL_DEFAULT,
          labelBackgroundLineWidth: 1,
          labelBackgroundOpacity: 1,
          labelBackgroundRadius: 4,
          labelBackgroundStroke: NODE_BORDER_COLOR,
          labelFill: NODE_LABEL_FILL,
          labelFontSize: 12,
          labelFontWeight: 500,
          labelMaxLines: 1,
          labelMaxWidth: 220,
          labelOffsetY: 20,
          labelPadding: [6, 10, 6, 10],
          labelPlacement: "bottom",
          labelText: truncateToWidth(label, 260, 6.5),
          labelTextOverflow: "...",
          labelWordWrap: true,
          lineWidth: 1.5,
          opacity: 1,
          shadowBlur: 8,
          shadowColor: "rgba(0, 0, 0, 0.12)",
          shadowOffsetY: 2,
          size: [DATA_ASSET_SIZE, DATA_ASSET_SIZE],
          stroke: color,
          zIndex: 2,
          ...(position ?? {}),
        },
        type: "circle",
      };
    }

    const hierarchyBadge =
      props.explorationMode === "hierarchy"
        ? (node.originalGlossary ?? node.glossaryName ?? node.group)
        : undefined;
    return {
      combo: combo && comboIds.has(combo) ? combo : undefined,
      data: { ontologyNode: node },
      id: node.id,
      style: {
        badge: Boolean(hierarchyBadge),
        badges: hierarchyBadge
          ? [
              {
                background: true,
                backgroundFill: color,
                backgroundLineWidth: 1,
                backgroundRadius: [8, 8, 0, 0],
                backgroundStroke: color,
                backgroundWidth: Math.max(24, modelNodeWidth - 8),
                fill: NODE_FILL_DEFAULT,
                fontSize: 10,
                fontWeight: 600,
                offsetX: -modelNodeWidth / 2 + 4,
                offsetY: -18,
                padding: [4, 4, 4, 4],
                placement: "top",
                text: truncateToWidth(String(hierarchyBadge), modelNodeWidth, 6),
                textAlign: "left",
              },
            ]
          : undefined,
        fill: NODE_FILL_DEFAULT,
        halo: selected,
        haloFill: NODE_SELECTED_HALO_FILL,
        haloLineWidth: NODE_SELECTED_HALO_LINE_WIDTH,
        labelFill: NODE_LABEL_FILL,
        labelFontSize: 14,
        labelFontWeight: 500,
        labelPadding: [9, 10, 9, 10],
        labelPlacement: "center",
        labelText: truncateToWidth(rawLabel, modelNodeWidth),
        lineWidth: selected ? 2.5 : 1,
        opacity: dimmed ? DIMMED_NODE_OPACITY : 1,
        radius: hierarchyBadge ? [0, 6, 6, 6] : 6,
        shadowBlur: 8,
        shadowColor: "rgba(0, 0, 0, 0.12)",
        shadowOffsetY: 2,
        size: [modelNodeWidth, MODEL_NODE_HEIGHT],
        stroke: selected ? NODE_SELECTED_STROKE : hierarchyBadge ? color : NODE_BORDER_COLOR,
        zIndex: 2,
        ...(position ?? {}),
      },
      type: "rect",
    };
  });

  return {
    combos: combos as unknown as GraphData["combos"],
    edges: edges as unknown as GraphData["edges"],
    nodes: nodes as unknown as GraphData["nodes"],
  };
}

function layoutOptions() {
  if (props.settings.layout === "hierarchical" && props.explorationMode === "data") {
    return { animation: false, type: "preset" };
  }
  if (props.settings.layout === "hierarchical") {
    return { animation: false, type: "preset" };
  }
  return { animation: false, type: "preset" };
}

function graphOptions(ignoreSavedPositions = false): GraphOptions {
  const rect = containerRef.value?.getBoundingClientRect();
  return {
    behaviors: [{ type: "drag-canvas" }, { type: "zoom-canvas" }, { type: "drag-element" }],
    combo: {
      style: (data) => data.style ?? {},
      type: ONTOLOGY_COMBO_TYPE,
    },
    container: containerRef.value as HTMLDivElement,
    data: toGraphData(ignoreSavedPositions),
    edge: {
      style: (data) => data.style ?? {},
      type: "polyline",
    },
    height: Math.max(rect?.height ?? 1, 1),
    layout: layoutOptions(),
    node: {
      style: (data) => data.style ?? {},
      type: (data) => String(data.type ?? "rect"),
    },
    padding: GRAPH_FIT_PADDING,
    theme: false,
    width: Math.max(rect?.width ?? 1, 1),
    zoom: DEFAULT_ZOOM,
    zoomRange: [MIN_ZOOM, MAX_ZOOM],
  };
}

function nodeHasPosition(node: { style?: unknown }) {
  const style = node.style as Record<string, unknown> | undefined;
  return typeof style?.x === "number" && typeof style?.y === "number";
}

function applyModelLayout(forceLayout: boolean) {
  const graph = graphRef.value;
  if (!graph || props.explorationMode === "data") {
    return;
  }

  if (props.settings.layout === "circular") {
    positionCircularNodes(forceLayout);
    return;
  }
  positionComboGridNodes(forceLayout);
}

function positionComboGridNodes(forceLayout: boolean) {
  const graph = graphRef.value;
  if (!graph) {
    return;
  }

  const combos = graph.getComboData();
  const nodesByCombo = new Map<string, ReturnType<Graph["getNodeData"]>>();
  const orphanNodes: ReturnType<Graph["getNodeData"]> = [];
  for (const node of graph.getNodeData()) {
    const comboId = typeof node.combo === "string" ? node.combo : String(node.combo ?? "");
    if (!comboId) {
      orphanNodes.push(node);
      continue;
    }
    const list = nodesByCombo.get(comboId) ?? [];
    list.push(node);
    nodesByCombo.set(comboId, list);
  }

  const updates: Array<{ id: string; style: Record<string, unknown> }> = [];
  const comboCols = Math.max(1, Math.ceil(Math.sqrt(Math.max(combos.length, 1))));
  const nodeHSep = 200;
  const nodeVSep = 80;
  const comboHGap = 160;
  const comboVGap = 180;
  let curX = 0;
  let curY = 0;
  let rowMaxH = 0;

  combos.forEach((combo, index) => {
    if (index > 0 && index % comboCols === 0) {
      curX = 0;
      curY += rowMaxH + comboVGap;
      rowMaxH = 0;
    }
    const nodes = nodesByCombo.get(String(combo.id)) ?? [];
    const innerCols = Math.max(1, Math.ceil(Math.sqrt(nodes.length)));
    const maxNodeWidth = nodes.reduce((max, node) => {
      const size = (node.style as Record<string, unknown> | undefined)?.size;
      const width = Array.isArray(size)
        ? Number(size[0]) || MODEL_NODE_MIN_WIDTH
        : MODEL_NODE_MIN_WIDTH;
      return Math.max(max, width);
    }, MODEL_NODE_MIN_WIDTH);
    nodes.forEach((node, nodeIndex) => {
      if (!forceLayout && nodeHasPosition(node)) {
        return;
      }
      const col = nodeIndex % innerCols;
      const row = Math.floor(nodeIndex / innerCols);
      updates.push({
        id: String(node.id),
        style: {
          ...(node.style as Record<string, unknown> | undefined),
          x:
            curX +
            COMBO_INTERIOR_PADDING_SIDES +
            col * (maxNodeWidth + nodeHSep) +
            maxNodeWidth / 2,
          y:
            curY +
            COMBO_INTERIOR_PADDING_TOP +
            row * (MODEL_NODE_HEIGHT + nodeVSep) +
            MODEL_NODE_HEIGHT / 2,
        },
      });
    });
    const innerRows = Math.ceil(Math.max(nodes.length, 1) / innerCols);
    const comboWidth =
      innerCols * maxNodeWidth + (innerCols - 1) * nodeHSep + COMBO_INTERIOR_PADDING_SIDES * 2;
    const comboHeight =
      innerRows * MODEL_NODE_HEIGHT +
      (innerRows - 1) * nodeVSep +
      COMBO_INTERIOR_PADDING_TOP +
      COMBO_INTERIOR_PADDING_SIDES;
    curX += comboWidth + comboHGap;
    rowMaxH = Math.max(rowMaxH, comboHeight);
  });

  if (orphanNodes.length > 0) {
    const bottomY = curY + rowMaxH + comboVGap;
    const cols = Math.max(1, Math.ceil(Math.sqrt(orphanNodes.length)));
    orphanNodes.forEach((node, index) => {
      if (!forceLayout && nodeHasPosition(node)) {
        return;
      }
      const col = index % cols;
      const row = Math.floor(index / cols);
      updates.push({
        id: String(node.id),
        style: {
          ...(node.style as Record<string, unknown> | undefined),
          x:
            COMBO_INTERIOR_PADDING_SIDES +
            col * (MODEL_NODE_MAX_WIDTH * 0.5 + nodeHSep) +
            MODEL_NODE_MIN_WIDTH,
          y: bottomY + row * (MODEL_NODE_HEIGHT + nodeVSep) + MODEL_NODE_HEIGHT / 2,
        },
      });
    });
  }

  if (updates.length) {
    graph.updateNodeData(updates);
  }
}

function positionCircularNodes(forceLayout: boolean) {
  const graph = graphRef.value;
  if (!graph) {
    return;
  }

  const combos = graph.getComboData();
  if (combos.length === 0) {
    const nodes = graph.getNodeData();
    const updates: Array<{ id: string; style: Record<string, unknown> }> = [];
    nodes.forEach((node, index) => {
      if (!forceLayout && nodeHasPosition(node)) {
        return;
      }
      const pos = circularPosition(index, nodes.length);
      updates.push({
        id: String(node.id),
        style: {
          ...(node.style as Record<string, unknown> | undefined),
          ...pos,
        },
      });
    });
    if (updates.length) {
      graph.updateNodeData(updates);
    }
    return;
  }

  const nodesByCombo = new Map<string, ReturnType<Graph["getNodeData"]>>();
  for (const node of graph.getNodeData()) {
    const comboId = typeof node.combo === "string" ? node.combo : String(node.combo ?? "");
    if (!comboId) {
      continue;
    }
    const list = nodesByCombo.get(comboId) ?? [];
    list.push(node);
    nodesByCombo.set(comboId, list);
  }

  const updates: Array<{ id: string; style: Record<string, unknown> }> = [];
  const gridCols = Math.max(1, Math.ceil(Math.sqrt(combos.length * 2)));
  let curX = 0;
  let curY = 0;
  let rowMaxH = 0;
  const gap = 280;
  combos.forEach((combo, comboIndex) => {
    if (comboIndex > 0 && comboIndex % gridCols === 0) {
      curX = 0;
      curY += rowMaxH + gap;
      rowMaxH = 0;
    }
    const nodes = nodesByCombo.get(String(combo.id)) ?? [];
    const count = nodes.length;
    const maxNodeWidth = nodes.reduce((max, node) => {
      const size = (node.style as Record<string, unknown> | undefined)?.size;
      const width = Array.isArray(size) ? Number(size[0]) || 120 : 120;
      return Math.max(max, width);
    }, 120);
    const ringRadius =
      count <= 1 ? 0 : Math.min(360, Math.max(80, (count * (maxNodeWidth + 60)) / (2 * Math.PI)));
    const comboWidth =
      (ringRadius === 0 ? maxNodeWidth : ringRadius * 2 + maxNodeWidth) +
      COMBO_INTERIOR_PADDING_SIDES * 2;
    const comboHeight =
      (ringRadius === 0 ? MODEL_NODE_HEIGHT : ringRadius * 2 + MODEL_NODE_HEIGHT) +
      COMBO_INTERIOR_PADDING_TOP +
      COMBO_INTERIOR_PADDING_SIDES;
    const centerX = curX + comboWidth / 2;
    const centerY = curY + COMBO_INTERIOR_PADDING_TOP + ringRadius + MODEL_NODE_HEIGHT / 2;
    nodes.forEach((node, index) => {
      if (!forceLayout && nodeHasPosition(node)) {
        return;
      }
      const angle = count <= 1 ? 0 : (Math.PI * 2 * index) / count - Math.PI / 2;
      updates.push({
        id: String(node.id),
        style: {
          ...(node.style as Record<string, unknown> | undefined),
          x: centerX + (count <= 1 ? 0 : ringRadius * Math.cos(angle)),
          y: centerY + (count <= 1 ? 0 : ringRadius * Math.sin(angle)),
        },
      });
    });
    curX += comboWidth + gap;
    rowMaxH = Math.max(rowMaxH, comboHeight);
  });

  if (updates.length) {
    graph.updateNodeData(updates);
  }
}

function recomputeGraphBounds() {
  const graph = graphRef.value;
  if (!graph) {
    graphBounds.value = null;
    return;
  }
  let maxY = -Infinity;
  for (const node of graph.getNodeData()) {
    try {
      const position = graph.getElementPosition(String(node.id));
      if (position) {
        maxY = Math.max(maxY, position[1]);
      }
    } catch {
      // 节点可能刚被过滤掉。
    }
  }
  graphBounds.value = maxY === -Infinity ? null : { maxY };
}

function suppressProgrammaticEdgeCheck(durationMs = 600) {
  if (suppressEdgeCheckTimer) {
    clearTimeout(suppressEdgeCheckTimer);
  }
  suppressEdgeCheck.value = true;
  suppressEdgeCheckTimer = setTimeout(() => {
    suppressEdgeCheck.value = false;
    suppressEdgeCheckTimer = null;
  }, durationMs);
}

function destroyGraph() {
  graphRef.value?.destroy();
  graphRef.value = null;
  graphBounds.value = null;
  clickedEdgeId.value = null;
}

async function enforceGraphZIndex() {
  const graph = graphRef.value;
  if (!graph) {
    return;
  }

  const zIndexes: Record<string, number> = {};
  for (const combo of graph.getComboData()) {
    zIndexes[String(combo.id)] = 0;
  }
  for (const edge of graph.getEdgeData()) {
    zIndexes[String(edge.id)] = 1;
  }
  for (const node of graph.getNodeData()) {
    zIndexes[String(node.id)] = 2;
  }
  if (Object.keys(zIndexes).length > 0) {
    await graph.setElementZIndex(zIndexes);
  }
  enforceGraphDisplayOrder();
}

interface GraphDisplayElement {
  toBack?: () => void;
  toFront?: () => void;
}

function graphDisplayElement(id: string): GraphDisplayElement | undefined {
  const graph = graphRef.value as unknown as
    | {
        context?: {
          element?: {
            getElement?: (id: string) => GraphDisplayElement | undefined;
          };
        };
      }
    | undefined;
  return graph?.context?.element?.getElement?.(id);
}

function enforceGraphDisplayOrder() {
  const graph = graphRef.value;
  if (!graph) {
    return;
  }

  for (const combo of graph.getComboData()) {
    graphDisplayElement(String(combo.id))?.toBack?.();
  }
  for (const edge of graph.getEdgeData()) {
    graphDisplayElement(String(edge.id))?.toFront?.();
  }
  for (const node of graph.getNodeData()) {
    graphDisplayElement(String(node.id))?.toFront?.();
  }
}

async function performRenderGraph(fit = false, forceLayout = false) {
  if (unmounted || !containerRef.value || props.data.nodes.length === 0) {
    return;
  }

  const layoutKey = `${props.explorationMode}:${props.settings.layout}`;
  const previousLayoutKey = lastLayoutKey;
  const layoutChanged = previousLayoutKey !== "" && previousLayoutKey !== layoutKey;
  const modeChanged =
    previousLayoutKey !== "" && previousLayoutKey.split(":")[0] !== props.explorationMode;
  lastLayoutKey = layoutKey;
  const shouldForceLayout = forceLayout || layoutChanged;

  if (modeChanged) {
    destroyGraph();
  }

  if (!graphRef.value) {
    const graph = markRaw(new Graph(graphOptions(shouldForceLayout)));
    graphRef.value = graph;
    bindEvents(graph);
    await graph.render();
    if (unmounted || graphRef.value !== graph) {
      return;
    }
    applyModelLayout(true);
    await graph.draw();
    if (unmounted || graphRef.value !== graph) {
      return;
    }
    await enforceGraphZIndex();
    await fitView(0);
    recomputeGraphBounds();
    emitPositions();
    return;
  }

  const graph = graphRef.value;
  graph.setOptions({
    combo: { style: (data) => data.style ?? {}, type: ONTOLOGY_COMBO_TYPE },
    edge: { style: (data) => data.style ?? {}, type: "polyline" },
    layout: layoutOptions(),
    node: {
      style: (data) => data.style ?? {},
      type: (data) => String(data.type ?? "rect"),
    },
    padding: GRAPH_FIT_PADDING,
  });
  graph.setData(toGraphData(shouldForceLayout));
  await graph.render();
  if (unmounted || graphRef.value !== graph) {
    return;
  }
  applyModelLayout(shouldForceLayout);
  await graph.draw();
  if (unmounted || graphRef.value !== graph) {
    return;
  }
  await enforceGraphZIndex();
  recomputeGraphBounds();
  emitPositions();
  if (fit) {
    await fitView(250);
  }
}

function renderGraph(fit = false, forceLayout = false) {
  renderQueue = renderQueue.catch(() => undefined).then(() => performRenderGraph(fit, forceLayout));
  return renderQueue;
}

function eventElementId(event: unknown) {
  const target = (event as { target?: { id?: unknown } })?.target;
  return typeof target?.id === "string" ? target.id : undefined;
}

function originalTargetClass(event: unknown) {
  let current = (event as { originalTarget?: unknown })?.originalTarget;
  for (let depth = 0; depth < 12; depth += 1) {
    if (!current || typeof current !== "object") {
      return undefined;
    }
    const shape = current as {
      className?: string;
      name?: string;
      parent?: unknown;
    };
    const key = shape.className ?? shape.name;
    if (typeof key === "string" && key.includes("badge-data-mode-load-more")) {
      return "loadMore";
    }
    current = shape.parent;
  }
  return undefined;
}

function bindEvents(graph: Graph) {
  graph.on(NodeEvent.CLICK, (event: unknown) => {
    const id = eventElementId(event);
    const node = id ? nodeById.value.get(id) : undefined;
    if (!node) {
      return;
    }
    emit("nodeClick", node, {
      loadMore: originalTargetClass(event) === "loadMore",
    });
  });
  graph.on(NodeEvent.DBLCLICK, (event: unknown) => {
    const id = eventElementId(event);
    const node = id ? nodeById.value.get(id) : undefined;
    if (node) {
      emit("nodeDoubleClick", node);
    }
  });
  graph.on(NodeEvent.DRAG_END, () => {
    emitPositions();
    recomputeGraphBounds();
  });
  graph.on(EdgeEvent.CLICK, (event: unknown) => {
    const id = eventElementId(event);
    clickedEdgeId.value = id ?? null;
    emit("edgeClick", id ? (edgeById.value.get(id) ?? null) : null);
    renderGraph(false);
  });
  graph.on(CanvasEvent.CLICK, () => {
    clickedEdgeId.value = null;
    emit("paneClick");
    renderGraph(false);
  });
  graph.on(GraphEvent.AFTER_TRANSFORM, () => {
    if (!suppressEdgeCheck.value) {
      recomputeGraphBounds();
    }
  });
}

function emitPositions() {
  const graph = graphRef.value;
  if (!graph) {
    return;
  }
  const positions: Record<string, { x: number; y: number }> = {};
  for (const node of props.data.nodes) {
    try {
      const position = graph.getElementPosition(node.id);
      if (position) {
        positions[node.id] = { x: position[0], y: position[1] };
      }
    } catch {
      // Element may not exist after a rapid filter update.
    }
  }
  emit("positionsReady", positions);
}

async function fitView(duration = 250) {
  try {
    suppressProgrammaticEdgeCheck(duration + 400);
    const graph = graphRef.value;
    if (!graph) {
      return;
    }
    await graph.fitView({ direction: "both", when: "always" }, { duration });
    if (graph.getZoom() > FIT_VIEW_MAX_ZOOM) {
      await graph.zoomTo(FIT_VIEW_MAX_ZOOM, { duration: 0 }, graph.getCanvasCenter());
    }
    emitPositions();
  } catch {
    // Fit view can fail while G6 is destroying a canvas.
  }
}

async function zoomIn() {
  suppressProgrammaticEdgeCheck();
  await graphRef.value?.zoomBy(1.2, { duration: 100 });
}

async function zoomOut() {
  suppressProgrammaticEdgeCheck();
  await graphRef.value?.zoomBy(0.8, { duration: 100 });
}

function downloadDataUrl(filename: string, dataUrl: string) {
  const link = document.createElement("a");
  link.download = filename;
  link.href = dataUrl;
  link.click();
}

async function exportPng() {
  try {
    const dataUrl = await graphRef.value?.toDataURL({
      mode: "overall",
      type: "image/png",
    });
    if (!dataUrl) {
      throw new Error("画布尚未渲染");
    }
    downloadDataUrl("ontology-graph.png", dataUrl);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "PNG 导出失败");
  }
}

async function exportSvg() {
  try {
    const graph = graphRef.value;
    const dataUrl = await graph?.toDataURL({
      mode: "overall",
      type: "image/png",
    });
    if (!dataUrl || !graph) {
      throw new Error("画布尚未渲染");
    }
    const [width, height] = graph.getCanvas().getSize();
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}"><image href="${dataUrl}" width="${width}" height="${height}"/></svg>`;
    const blob = new Blob([svg], { type: "image/svg+xml" });
    const url = URL.createObjectURL(blob);
    downloadDataUrl("ontology-graph-raster.svg", url);
    URL.revokeObjectURL(url);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "SVG 导出失败");
  }
}

watch(
  () => [
    props.data.nodes.map((node) => node.id).join("|"),
    props.data.edges.map((edge) => ontologyEdgeKey(edge)).join("|"),
    props.explorationMode,
    props.settings.layout,
  ],
  () => renderGraph(true, true)
);

watch(
  () => [
    props.settings.showEdgeLabels,
    props.selectedNodeId,
    clickedEdgeId.value,
    props.data.nodes
      .map(
        (node) =>
          `${node.id}:${node.assetCount ?? 0}:${node.loadedAssetCount ?? 0}:${node.isLoadingAssets ?? false}`
      )
      .join("|"),
  ],
  () => renderGraph(false)
);

useResizeObserver(containerRef, () => {
  const rect = containerRef.value?.getBoundingClientRect();
  if (!rect || !graphRef.value) {
    return;
  }
  graphRef.value.setSize(Math.max(rect.width, 1), Math.max(rect.height, 1));
  recomputeGraphBounds();
});

onMounted(async () => {
  unmounted = false;
  await nextTick();
  await renderGraph(true, true);
});

onBeforeUnmount(() => {
  unmounted = true;
  if (suppressEdgeCheckTimer) {
    clearTimeout(suppressEdgeCheckTimer);
  }
  destroyGraph();
});

defineExpose({
  exportPng,
  exportSvg,
  fitView,
  zoomIn,
  zoomOut,
});
</script>

<template>
  <div class="ontology-g6-container h-full min-h-0 w-full" ref="containerRef" />
</template>
