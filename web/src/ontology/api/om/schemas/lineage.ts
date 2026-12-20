import type { MetadataAsset, SearchQueryFilter, TagLabel } from "./explore";

export type LineageDirection = "upstream" | "downstream";

export type LineagePlatformView = "None" | "Service" | "Domain" | "DataProduct";

export type LineagePlatformViewParam = "service" | "domain" | "dataProduct";

export type PipelineViewMode = "node" | "edge";

export interface LineageConfig {
  downstreamDepth: number;
  nodesPerLayer: number;
  pipelineViewMode: PipelineViewMode;
  upstreamDepth: number;
}

export interface LineageEntityReference {
  deleted?: boolean;
  displayName?: string;
  fullyQualifiedName?: string;
  id?: string;
  name?: string;
  type?: string;
}

export interface LineageEdgeEndpointRef {
  fqnHash?: string;
  fullyQualifiedName?: string;
  id?: string;
  type?: string;
}

export type LineageEdgeEndpoint = LineageEdgeEndpointRef | string;

export interface ColumnLineage {
  fromColumn?: string;
  fromColumns?: string[];
  toColumn?: string;
}

export interface LineageChildData {
  children?: LineageChildData[];
  constraint?: string;
  dataType?: string;
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  name: string;
}

export interface EdgeDetails {
  columns?: ColumnLineage[];
  description?: string;
  docId?: string;
  extraInfo?: EdgeDetails;
  fromEntity: LineageEdgeEndpoint;
  /** OM 2.0.7 线格式信封：getLineage 边详情嵌套于 lineageDetails，图构建前统一解包为扁平键 */
  lineageDetails?: Omit<EdgeDetails, "fromEntity" | "toEntity" | "extraInfo" | "lineageDetails"> & {
    columnsLineage?: ColumnLineage[];
  };
  pipeline?: LineageEntityReference;
  pipelineEntityType?: "pipeline" | "storedProcedure" | string;
  source?: string;
  sqlQuery?: string;
  tempLineageTables?: unknown[];
  toEntity: LineageEdgeEndpoint;
}

export interface TempLineageTable {
  fromEntity?: string;
  toEntity?: string;
}

export interface LineageNodeData extends MetadataAsset {
  charts?: MetadataAsset[];
  direction?: LineageDirection;
  downstreamExpandPerformed?: boolean;
  fields?: LineageChildData[];
  flattenChildren?: unknown;
  isTempTable?: boolean;
  lineageKey?: string;
  messageSchema?: unknown;
  mlFeatures?: LineageChildData[];
  nodeDepth?: number;
  pagination_data?: {
    childrenLength: number;
    index: number;
    parentId: string;
  };
  paging?: {
    entityDownstreamCount?: number;
    entityUpstreamCount?: number;
  };
  requestSchema?: unknown;
  responseSchema?: unknown;
  upstreamExpandPerformed?: boolean;
  upstreamLineage?: unknown[];
}

export interface LineageDataNode {
  entity: LineageNodeData;
  nodeDepth?: number;
  paging?: {
    entityDownstreamCount?: number;
    entityUpstreamCount?: number;
  };
}

export interface LineageData {
  downstreamEdges?: EdgeDetails[] | Record<string, EdgeDetails>;
  edges?: EdgeDetails[];
  nodes?: LineageNodeData[] | Record<string, LineageDataNode | LineageNodeData>;
  upstreamEdges?: EdgeDetails[] | Record<string, EdgeDetails>;
}

export interface LineageGraphNode {
  data: {
    entity: LineageNodeData;
    hasIncomers: boolean;
    hasOutgoers: boolean;
    isDownstreamNode: boolean;
    isRootNode: boolean;
    isUpstreamNode: boolean;
    isColumnLineageEnabled?: boolean;
    isDataQualityNode?: boolean;
    nodeDepth?: number;
    nodeId: string;
    paging?: LineageNodeData["paging"];
    columnsHavingLineage?: string[];
  };
  id: string;
  position: { x: number; y: number };
  type: "lineage";
}

export interface LineageGraphEdge {
  animated?: boolean;
  data: EdgeDetails;
  id: string;
  label?: string;
  markerEnd?: string;
  source: string;
  sourceHandle?: string;
  style?: Record<string, string | number>;
  target: string;
  targetHandle?: string;
  type?: string;
}

export interface LineageImpactAnalysisResult {
  depth?: number;
  domain?: LineageEntityReference;
  fromColumn?: string;
  fromEntity?: LineageEntityReference;
  node?: LineageNodeData;
  owner?: LineageEntityReference;
  pipeline?: LineageEntityReference;
  tags?: TagLabel[];
  toColumn?: string;
  toEntity?: LineageEntityReference;
}

export interface LineagePagingInfo {
  downstreamDepthInfo?: Array<{ depth: number; entityCount: number }>;
  maxDownstreamDepth?: number;
  maxUpstreamDepth?: number;
  totalDownstreamEntities?: number;
  totalUpstreamEntities?: number;
  upstreamDepthInfo?: Array<{ depth: number; entityCount: number }>;
}

export interface AddLineageRequest {
  edge: {
    fromEntity: LineageEdgeEndpointRef;
    lineageDetails?: {
      columnsLineage?: ColumnLineage[];
      description?: string;
      pipeline?: LineageEntityReference;
      source?: string;
      sqlQuery?: string;
    };
    toEntity: LineageEdgeEndpointRef;
  };
}

export interface LineageExportResponse {
  jobId?: string;
  message?: string;
  status?: string;
}

export interface LineageSearchParams {
  deleted?: boolean;
  query?: string;
  queryFilter?: SearchQueryFilter;
  size?: number;
}

export type FkCandidateStatus = "invalid" | "linked" | "new";

export interface FkCandidateItem {
  constraintColumns: string[];
  from: { fqn: string; name: string };
  key: string;
  reason?: string;
  referredColumns: string[];
  status: FkCandidateStatus;
  to: { fqn: string; name: string };
}

export interface FkCandidatesResponse {
  candidates: FkCandidateItem[];
  service?: string | null;
  summary: { invalid: number; linked: number; new: number };
}

export interface FkConfirmItem {
  detail?: string;
  key: string;
  result: "created" | "error" | "merged";
}

export interface FkConfirmResponse {
  results: FkConfirmItem[];
  summary: { created: number; error: number; merged: number };
}

export interface FkConfirmPayload {
  fromFqn: string;
  toFqn: string;
}
