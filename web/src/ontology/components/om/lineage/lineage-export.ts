import { toPng } from "html-to-image";

import type { LineageGraphNode } from "@/ontology/api/om";
import { LINEAGE_NODE_HEIGHT, LINEAGE_NODE_WIDTH } from "./lineage-layout";

export type LineageExportType = "PNG";

const LINEAGE_EXPORT_SELECTOR = "#lineage-container .vue-flow__viewport";
const MIN_EXPORT_WIDTH = 1000;
const MIN_EXPORT_HEIGHT = 800;
const MAX_EXPORT_WIDTH = 6000;
const MAX_EXPORT_HEIGHT = 4200;
const EXPORT_PADDING = 20;
const EXPORT_CONTENT_PADDING = 80;
const DESIRED_EXPORT_PIXEL_RATIO = 3;
const MAX_CANVAS_EDGE = 16000;
const DEFAULT_EDGE_COLOR = "#b1b1b7";

function downloadImage(dataUrl: string, fileName: string) {
  const link = document.createElement("a");
  link.download = `${fileName}.png`;
  link.href = dataUrl;
  link.click();
}

function safeFileName(value: string) {
  return value.trim().replace(/[\\/:*?"<>|]+/g, "-") || "lineage";
}

function getNodeSize(node: LineageGraphNode) {
  const element = document.querySelector<HTMLElement>(
    `.vue-flow__node[data-id="${CSS.escape(node.id)}"]`
  );
  if (!element) {
    return {
      height: LINEAGE_NODE_HEIGHT,
      width: LINEAGE_NODE_WIDTH,
    };
  }

  return {
    height: element.offsetHeight || LINEAGE_NODE_HEIGHT,
    width: element.offsetWidth || LINEAGE_NODE_WIDTH,
  };
}

function getNodesBounds(nodes: LineageGraphNode[]) {
  if (nodes.length === 0) {
    return {
      xMax: MIN_EXPORT_WIDTH,
      xMin: 0,
      yMax: MIN_EXPORT_HEIGHT,
      yMin: 0,
    };
  }

  return nodes.reduce(
    (bounds, node) => {
      const { height, width } = getNodeSize(node);
      const xMin = Math.min(bounds.xMin, node.position.x);
      const yMin = Math.min(bounds.yMin, node.position.y);
      const xMax = Math.max(bounds.xMax, node.position.x + width);
      const yMax = Math.max(bounds.yMax, node.position.y + height);

      return { xMax, xMin, yMax, yMin };
    },
    {
      xMax: Number.NEGATIVE_INFINITY,
      xMin: Number.POSITIVE_INFINITY,
      yMax: Number.NEGATIVE_INFINITY,
      yMin: Number.POSITIVE_INFINITY,
    }
  );
}

function clamp(value: number, min: number, max: number) {
  return Math.min(Math.max(value, min), max);
}

function getExportSize(bounds: ReturnType<typeof getNodesBounds>) {
  const boundsWidth = Math.max(bounds.xMax - bounds.xMin, 1);
  const boundsHeight = Math.max(bounds.yMax - bounds.yMin, 1);

  return {
    height: clamp(
      Math.ceil(boundsHeight + EXPORT_CONTENT_PADDING * 2),
      MIN_EXPORT_HEIGHT,
      MAX_EXPORT_HEIGHT
    ),
    width: clamp(
      Math.ceil(boundsWidth + EXPORT_CONTENT_PADDING * 2),
      MIN_EXPORT_WIDTH,
      MAX_EXPORT_WIDTH
    ),
  };
}

function getExportViewport(
  bounds: ReturnType<typeof getNodesBounds>,
  width: number,
  height: number
) {
  const boundsWidth = Math.max(bounds.xMax - bounds.xMin, 1);
  const boundsHeight = Math.max(bounds.yMax - bounds.yMin, 1);
  const zoom = Math.min(
    (width - EXPORT_CONTENT_PADDING * 2) / boundsWidth,
    (height - EXPORT_CONTENT_PADDING * 2) / boundsHeight,
    1
  );
  const x = (width - boundsWidth * zoom) / 2 - bounds.xMin * zoom;
  const y = (height - boundsHeight * zoom) / 2 - bounds.yMin * zoom;

  return { x, y, zoom };
}

function getExportPixelRatio(width: number, height: number) {
  const canvasWidth = width + EXPORT_PADDING * 2;
  const canvasHeight = height + EXPORT_PADDING * 2;

  return Math.min(
    DESIRED_EXPORT_PIXEL_RATIO,
    MAX_CANVAS_EDGE / canvasWidth,
    MAX_CANVAS_EDGE / canvasHeight
  );
}

function resolvedCssValue(element: Element, property: keyof CSSStyleDeclaration) {
  const value = getComputedStyle(element)[property];

  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

function restoreAttribute(element: Element, name: string, value: string | null) {
  if (value === null) {
    element.removeAttribute(name);
    return;
  }

  element.setAttribute(name, value);
}

function prepareEdgesForExport(exportElement: HTMLElement) {
  const cleanups: Array<() => void> = [];
  const edgePaths = exportElement.querySelectorAll<SVGPathElement>(".vue-flow__edge-path");

  edgePaths.forEach((path) => {
    const edge = path.closest<SVGGElement>(".vue-flow__edge");
    const edgeId = edge?.dataset.id ?? "";
    const isColumnEdge = edgeId.startsWith("column-");
    const previousStyle = path.getAttribute("style");
    const previousStroke = path.getAttribute("stroke");
    const previousStrokeWidth = path.getAttribute("stroke-width");
    const previousStrokeOpacity = path.getAttribute("stroke-opacity");
    const previousStrokeDasharray = path.getAttribute("stroke-dasharray");
    const previousFill = path.getAttribute("fill");
    const stroke = resolvedCssValue(path, "stroke") ?? DEFAULT_EDGE_COLOR;
    const strokeWidth = resolvedCssValue(path, "strokeWidth") ?? "2";
    const strokeOpacity = resolvedCssValue(path, "strokeOpacity") ?? "1";
    const strokeDasharray = isColumnEdge ? resolvedCssValue(path, "strokeDasharray") : "none";

    path.style.animation = "none";
    path.style.stroke = stroke;
    path.style.strokeWidth = strokeWidth;
    path.style.strokeOpacity = strokeOpacity;
    path.style.fill = "none";
    path.setAttribute("stroke", stroke);
    path.setAttribute("stroke-width", strokeWidth);
    path.setAttribute("stroke-opacity", strokeOpacity);
    path.setAttribute("fill", "none");
    path.setAttribute(
      "stroke-dasharray",
      strokeDasharray && strokeDasharray !== "none" ? strokeDasharray : "none"
    );

    cleanups.push(() => {
      restoreAttribute(path, "style", previousStyle);
      restoreAttribute(path, "stroke", previousStroke);
      restoreAttribute(path, "stroke-width", previousStrokeWidth);
      restoreAttribute(path, "stroke-opacity", previousStrokeOpacity);
      restoreAttribute(path, "stroke-dasharray", previousStrokeDasharray);
      restoreAttribute(path, "fill", previousFill);
    });
  });

  const markerShapes = exportElement.querySelectorAll<SVGElement>(".vue-flow__arrowhead polyline");

  markerShapes.forEach((shape) => {
    const previousStyle = shape.getAttribute("style");
    const previousStroke = shape.getAttribute("stroke");
    const previousFill = shape.getAttribute("fill");
    const previousStrokeWidth = shape.getAttribute("stroke-width");
    const stroke = resolvedCssValue(shape, "stroke") ?? DEFAULT_EDGE_COLOR;
    const fill = resolvedCssValue(shape, "fill") ?? stroke;
    const strokeWidth = resolvedCssValue(shape, "strokeWidth") ?? "1";

    shape.style.stroke = stroke;
    shape.style.fill = fill === "none" ? stroke : fill;
    shape.style.strokeWidth = strokeWidth;
    shape.setAttribute("stroke", stroke);
    shape.setAttribute("fill", fill === "none" ? stroke : fill);
    shape.setAttribute("stroke-width", strokeWidth);

    cleanups.push(() => {
      restoreAttribute(shape, "style", previousStyle);
      restoreAttribute(shape, "stroke", previousStroke);
      restoreAttribute(shape, "fill", previousFill);
      restoreAttribute(shape, "stroke-width", previousStrokeWidth);
    });
  });

  return () => {
    cleanups.reverse().forEach((cleanup) => {
      cleanup();
    });
  };
}

export async function exportLineagePng(params: { fileName: string; nodes: LineageGraphNode[] }) {
  const exportElement = document.querySelector<HTMLElement>(LINEAGE_EXPORT_SELECTOR);

  if (!exportElement) {
    throw new Error("未找到可导出的血缘画布");
  }

  const bounds = getNodesBounds(params.nodes);
  const { height: imageHeight, width: imageWidth } = getExportSize(bounds);
  const viewport = getExportViewport(bounds, imageWidth, imageHeight);
  const pixelRatio = getExportPixelRatio(imageWidth, imageHeight);
  const restoreEdges = prepareEdgesForExport(exportElement);

  try {
    const dataUrl = await toPng(exportElement, {
      backgroundColor: "#ffffff",
      filter: (node) =>
        !(node instanceof SVGPathElement && node.classList.contains("vue-flow__edge-interaction")),
      height: imageHeight + EXPORT_PADDING * 2,
      pixelRatio,
      quality: 1,
      style: {
        height: `${imageHeight}px`,
        margin: `${EXPORT_PADDING}px`,
        minHeight: `${MIN_EXPORT_HEIGHT}px`,
        minWidth: `${MIN_EXPORT_WIDTH}px`,
        transform: `translate(${viewport.x}px, ${viewport.y}px) scale(${viewport.zoom})`,
        transformOrigin: "0 0",
        width: `${imageWidth}px`,
      },
      width: imageWidth + EXPORT_PADDING * 2,
    });

    downloadImage(dataUrl, safeFileName(params.fileName));
  } finally {
    restoreEdges();
  }
}
