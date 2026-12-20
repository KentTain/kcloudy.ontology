import type { EntityReference } from "./explore";

export type AlertType =
  | "ActivityFeed"
  | "Custom"
  | "GovernanceWorkflowChangeEvent"
  | "Notification"
  | "Observability";

export type AlertProviderType = "automation" | "system" | "user";
export type SubscriptionCategory =
  | "Admins"
  | "Assignees"
  | "External"
  | "Followers"
  | "Mentions"
  | "Owners"
  | "Teams"
  | "Users";
export type SubscriptionType =
  | "ActivityFeed"
  | "Email"
  | "GChat"
  | "GovernanceWorkflowChangeEvent"
  | "MsTeams"
  | "Slack"
  | "Webhook";
export type AlertEffect = "exclude" | "include";
export type AlertInputType = "none" | "runtime" | "static";
export type AlertPrefixCondition = "AND" | "OR";
export type AlertAuthType = "bearer" | "none" | "oauth2";
export type AlertHttpMethod = "POST" | "PUT";
export type AlertEventStatus = "failed" | "pending" | "successful";

export interface AlertWebhookConfig {
  authType?: {
    clientId?: string;
    clientSecret?: string;
    scope?: string;
    secretKey?: string;
    tokenUrl?: string;
    type: AlertAuthType;
  };
  endpoint?: string;
  headers?: Record<string, string> | Array<KeyValuePair>;
  httpMethod?: AlertHttpMethod;
  queryParams?: Record<string, string> | Array<KeyValuePair>;
  receivers?: string[];
  sendToAdmins?: boolean;
  sendToFollowers?: boolean;
  sendToOwners?: boolean;
  [key: string]: unknown;
}

export interface KeyValuePair {
  key: string;
  value: string;
}

export interface AlertDestinationStatusDetails {
  reason?: string;
  status?: string;
  statusCode?: number;
}

export interface AlertDestination {
  category?: SubscriptionCategory;
  config?: AlertWebhookConfig;
  destinationType?: SubscriptionType | SubscriptionCategory;
  downstreamDepth?: number;
  id?: string;
  notifyDownstream?: boolean;
  readTimeout?: number;
  statusDetails?: AlertDestinationStatusDetails;
  timeout?: number;
  type?: SubscriptionType;
}

export interface AlertFilterRule {
  arguments?: string[];
  condition?: string;
  description?: string;
  displayName?: string;
  effect?: AlertEffect;
  fullyQualifiedName?: string;
  inputType?: AlertInputType;
  name?: string;
  prefixCondition?: AlertPrefixCondition;
}

export interface AlertRuleInputArgument {
  input?: string[];
  name?: string;
}

export interface AlertRuleInput {
  arguments?: AlertRuleInputArgument[];
  effect?: AlertEffect;
  name?: string;
  prefixCondition?: AlertPrefixCondition;
}

export interface AlertFilteringInput {
  actions?: AlertRuleInput[];
  filters?: AlertRuleInput[];
}

export interface AlertFilteringRules {
  actions?: AlertFilterRule[];
  resources?: string[];
  rules?: AlertFilterRule[];
}

export interface EventSubscription {
  alertType?: AlertType;
  description?: string;
  destinations?: AlertDestination[];
  displayName?: string;
  filteringRules?: AlertFilteringRules;
  fullyQualifiedName?: string;
  href?: string;
  id: string;
  input?: AlertFilteringInput;
  name: string;
  owners?: EntityReference[];
  provider?: AlertProviderType;
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
}

export interface CreateEventSubscription {
  alertType: AlertType;
  description?: string;
  destinations: AlertDestination[];
  displayName?: string;
  filteringRules: {
    resources: string[];
  };
  input?: AlertFilteringInput;
  name: string;
  owners?: Array<Pick<EntityReference, "id" | "type">>;
  provider: AlertProviderType;
}

export interface AlertFormValues {
  alertType: AlertType;
  description: string;
  destinations: AlertDestination[];
  displayName: string;
  input: AlertFilteringInput;
  name?: string;
  provider: AlertProviderType;
  readTimeout: number;
  resources: string[];
  timeout: number;
}

export interface FilterResourceDescriptor {
  name?: string;
  supportedActions?: AlertFilterRule[];
  supportedFilters?: AlertFilterRule[];
}

export interface AlertListParams {
  after?: string;
  alertType?: AlertType;
  before?: string;
  include?: string;
  limit?: number;
  page?: number;
  signal?: AbortSignal;
  size?: number;
  status?: string;
}

export interface AlertListResponse {
  data: EventSubscription[];
  paging: {
    after?: string;
    before?: string;
    limit?: number;
    offset?: number;
    total: number;
  };
}

export interface AlertListResult {
  items: EventSubscription[];
  page: number;
  size: number;
  total: number;
}

export interface AlertPatchOperation {
  op: "add" | "remove" | "replace";
  path: string;
  value?: unknown;
}

export interface AlertTypedEvent {
  event?: AlertChangeEvent;
  status?: AlertEventStatus;
  timestamp?: number;
}

export interface AlertChangeEvent {
  changeDescription?: unknown;
  currentVersion?: number;
  entityFullyQualifiedName?: string;
  entityId?: string;
  entityType?: string;
  eventType?: string;
  id?: string;
  previousVersion?: number;
  timestamp?: number;
  userName?: string;
  [key: string]: unknown;
}

export interface AlertEventsResponse {
  data: AlertTypedEvent[];
  paging: {
    limit?: number;
    offset?: number;
    total: number;
  };
}

export interface AlertEventsRecord {
  failedEventsCount?: number;
  pendingEventsCount?: number;
  successfulEventsCount?: number;
  totalEventsCount?: number;
}

export interface AlertDiagnosticInfo extends AlertEventsRecord {
  currentOffset?: number | string;
  hasProcessedAllEvents?: boolean;
  latestOffset?: number | string;
  relevantUnprocessedEventsCount?: number;
  relevantUnprocessedEventsList?: AlertChangeEvent[];
  startingOffset?: number | string;
  totalUnprocessedEventsCount?: number;
  totalUnprocessedEventsList?: AlertChangeEvent[];
}

export interface AlertResourceFunctionsResponse {
  data: FilterResourceDescriptor[];
  paging?: {
    total?: number;
  };
}
