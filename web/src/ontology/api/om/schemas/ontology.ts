import type { EntityReference, MetadataAsset, TagLabel } from "./explore";
import type { GlossaryTerm } from "./glossary";
import type { MetricExpression, MetricGranularity, MetricType, UnitOfMeasurement } from "./metrics";

export type RdfExportFormat = "jsonld" | "ntriples" | "rdfxml" | "turtle";

export interface RdfStatusResponse {
  enabled?: boolean;
  rdfEnabled?: boolean;
  status?: boolean | string;
}

export interface RdfGraphNode {
  description?: string;
  entityId?: string;
  fullyQualifiedName?: string;
  glossaryId?: string;
  group?: string;
  id: string;
  label?: string;
  name?: string;
  owner?: string;
  tags?: Array<{ name?: string; tagFQN: string }>;
  title?: string;
  type?: string;
}

export interface RdfGraphEdge {
  from: string;
  label?: string;
  relationType?: string;
  to: string;
}

export interface RdfGraphFilterOption {
  count: number;
  id: string;
  label: string;
}

export interface RdfGraphFilterOptions {
  entityTypes: RdfGraphFilterOption[];
  relationshipTypes: RdfGraphFilterOption[];
}

export interface RdfGraphData {
  edges?: RdfGraphEdge[];
  error?: string;
  filterOptions?: RdfGraphFilterOptions;
  nodes: RdfGraphNode[];
  source?: "database" | "rdf" | string;
  totalEdges?: number;
  totalNodes?: number;
}

export interface RdfGraphParams {
  glossaryId?: string;
  includeIsolated?: boolean;
  limit?: number;
  offset?: number;
  signal?: AbortSignal;
  termId?: string;
}

export interface RdfEntityGraphParams {
  depth?: number;
  entityId?: string;
  entityType?: string;
  entityTypes?: string[];
  format?: "jsonld" | "ntriples" | "rdfxml" | "turtle";
  relationshipTypes?: string[];
  signal?: AbortSignal;
}

export interface RdfExportParams {
  format: RdfExportFormat;
  glossaryId: string;
  signal?: AbortSignal;
}

export interface GlossaryTermsAssetCountsParams {
  glossaryFqn?: string;
  signal?: AbortSignal;
}

export type GlossaryTermsAssetCountsResponse =
  | Record<string, number>
  | {
      counts?: Record<string, number>;
      data?: Record<string, number>;
    };

export interface GlossaryTermsByIdsParams {
  fields?: string | string[];
  ids: string[];
  signal?: AbortSignal;
}

export interface MetricsListParams {
  fields?: string | string[];
  limit?: number;
  offset?: number;
  signal?: AbortSignal;
}

export interface Metric {
  certification?: unknown;
  customUnitOfMeasurement?: string;
  dataProducts?: EntityReference[];
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: EntityReference[];
  extension?: Record<string, unknown>;
  followers?: EntityReference[];
  fullyQualifiedName?: string;
  granularity?: MetricGranularity;
  href?: string;
  id?: string;
  metricExpression?: MetricExpression;
  metricType?: MetricType;
  name: string;
  owners?: EntityReference[];
  relatedMetrics?: EntityReference[];
  reviewers?: EntityReference[];
  tags?: TagLabel[];
  type?: "metric" | string;
  unitOfMeasurement?: UnitOfMeasurement;
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
  votes?: {
    downVotes?: number;
    downVoters?: EntityReference[];
    upVotes?: number;
    upVoters?: EntityReference[];
  };
}

export interface MetricsListResponse {
  data?: Metric[];
  items?: Metric[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
  total?: number;
}

export interface OntologyAssetSearchParams {
  from?: number;
  signal?: AbortSignal;
  size?: number;
  termFqn: string;
}

export interface OntologyAssetSearchResult {
  items: MetadataAsset[];
  total: number;
}

export interface OntologyTermResolutionResult {
  data?: GlossaryTerm[];
  items?: GlossaryTerm[];
}
