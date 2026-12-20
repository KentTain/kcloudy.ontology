/**
 * 三期子域 API：告警订阅/通知模板/KPI 与洞察/质量定义库/incident
 *
 * ⚠️ 取数语义：apiClient 响应拦截器已解包一层（await 结果 = HTTP body）。
 * 工厂列表为 OM 形态 {data, paging}（读 .data）；子资源端点多带
 * {code, data} 信封（读 .data 取 payload）；个别端点裸体返回（直接用 body）。
 */

import { apiClient } from "@/framework/api/client";
import { type ApiResponse, unwrap } from "@/framework/api/types";
import type { OmListResponse } from "@/ontology/types";

// ========== 告警订阅（eventSubscriptions） ==========

export interface EventSubscription {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  description?: string;
  enabled?: boolean;
  destinations?: { type?: string; url?: string }[];
  filter?: { entityType?: string; changeType?: string };
  [key: string]: unknown;
}

export interface AlertDelivery {
  id: string;
  subscriptionName?: string;
  eventType?: string;
  entityFQN?: string;
  status: "success" | "failed" | "dead";
  attempts?: number;
  lastError?: string | null;
  deliveredAt?: string | null;
}

export interface AlertStatus {
  subscriptionId?: string;
  processedCount?: number;
  failedCount?: number;
  deadCount?: number;
  lastDeliveryAt?: string | null;
  recentErrors?: { at?: string; error?: string }[];
  [key: string]: unknown;
}

export async function listEventSubscriptions(limit = 200): Promise<EventSubscription[]> {
  const response = await apiClient.get<
    OmListResponse<EventSubscription>,
    OmListResponse<EventSubscription>
  >("/ontology/api/v1/eventSubscriptions", { params: { limit } });
  return response.data ?? [];
}

/** 全订阅状态列表（含投递摘要，主列表一次取全） */
export async function listSubscriptionStatuses(): Promise<
  (AlertStatus & {
    subscriptionId: string;
    name: string;
    enabled: boolean;
    destinations: { type?: string; url?: string }[];
  })[]
> {
  const response = await apiClient.get<
    ApiResponse<
      (AlertStatus & {
        subscriptionId: string;
        name: string;
        enabled: boolean;
        destinations: { type?: string; url?: string }[];
      })[]
    >,
    ApiResponse<
      (AlertStatus & {
        subscriptionId: string;
        name: string;
        enabled: boolean;
        destinations: { type?: string; url?: string }[];
      })[]
    >
  >("/ontology/api/v1/eventSubscriptions/status");
  return response.data ?? [];
}

export async function getSubscriptionStatus(id: string): Promise<AlertStatus> {
  const response = await apiClient.get<AlertStatus, AlertStatus>(
    `/ontology/api/v1/eventSubscriptions/${id}/status`
  );
  return response;
}

export async function listSubscriptionEvents(
  id: string,
  kind: "processedEvents" | "failedEvents"
): Promise<AlertDelivery[]> {
  const response = await apiClient.get<
    ApiResponse<{ events: AlertDelivery[] }>,
    ApiResponse<{ events: AlertDelivery[] }>
  >(`/ontology/api/v1/eventSubscriptions/${id}/${kind}`);
  return response.data?.events ?? [];
}

export async function testDestination(body: {
  destination: { type: string; url: string };
  sampleEvent?: Record<string, unknown>;
}): Promise<{ success: boolean; error?: string | null }> {
  const response = await apiClient.post<
    ApiResponse<{ success: boolean; error?: string | null }>,
    ApiResponse<{ success: boolean; error?: string | null }>
  >("/ontology/api/v1/eventSubscriptions/testDestination", body);
  return unwrap(response);
}

// ========== 通知模板（notificationTemplates） ==========

export interface NotificationTemplate {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  description?: string;
  templateBody?: string;
  isDefault?: boolean;
  [key: string]: unknown;
}

export async function listNotificationTemplates(limit = 200): Promise<NotificationTemplate[]> {
  const response = await apiClient.get<
    OmListResponse<NotificationTemplate>,
    OmListResponse<NotificationTemplate>
  >("/ontology/api/v1/notificationTemplates", { params: { limit } });
  return response.data ?? [];
}

export function createNotificationTemplate(body: {
  name: string;
  displayName?: string;
  templateBody: string;
}) {
  return apiClient.post("/ontology/api/v1/notificationTemplates", body);
}

export function updateNotificationTemplate(id: string, body: { templateBody: string }) {
  return apiClient.put(`/ontology/api/v1/notificationTemplates/${id}`, body);
}

export function resetNotificationTemplate(id: string) {
  return apiClient.post(`/ontology/api/v1/notificationTemplates/${id}/reset`);
}

export function validateTemplate(templateBody: string) {
  return apiClient.post("/ontology/api/v1/notificationTemplates/validate", { templateBody });
}

export function renderTemplate(templateBody: string, sampleEvent: Record<string, unknown>) {
  return apiClient.post<ApiResponse<{ rendered: string }>, ApiResponse<{ rendered: string }>>(
    "/ontology/api/v1/notificationTemplates/render",
    { templateBody, sampleEvent }
  );
}

// ========== KPI 与洞察（kpis / insightCharts / reportData / systemCharts） ==========

export interface Kpi {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  description?: string;
  metric?: string;
  targetValue?: number;
  direction?: "atLeast" | "atMost";
  dataInsightChart?: { fullyQualifiedName?: string } | string;
  [key: string]: unknown;
}

export interface InsightChart {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  chartType?: string;
  [key: string]: unknown;
}

export interface KpiResult {
  id: string;
  kpiFQN?: string;
  value: number;
  targetValue?: number;
  metTarget: boolean;
  producedAt: string;
  evaluatedAt?: string;
}

export async function listKpis(limit = 200): Promise<Kpi[]> {
  const response = await apiClient.get<OmListResponse<Kpi>, OmListResponse<Kpi>>(
    "/ontology/api/v1/kpis",
    {
      params: { limit },
    }
  );
  return response.data ?? [];
}

export function createKpi(body: Record<string, unknown>) {
  return apiClient.post("/ontology/api/v1/kpis", body);
}

export function updateKpi(id: string, body: Record<string, unknown>) {
  return apiClient.put(`/ontology/api/v1/kpis/${id}`, body);
}

export async function listInsightCharts(limit = 200): Promise<InsightChart[]> {
  const response = await apiClient.get<OmListResponse<InsightChart>, OmListResponse<InsightChart>>(
    "/ontology/api/v1/insightCharts",
    { params: { limit } }
  );
  return response.data ?? [];
}

export function aggregateChart(id: string, body: Record<string, unknown>) {
  return apiClient.post(`/ontology/api/v1/insightCharts/${id}/aggregate`, body);
}

export async function getLatestKpiResult(id: string): Promise<KpiResult | null> {
  const response = await apiClient.get<ApiResponse<KpiResult>, ApiResponse<KpiResult>>(
    `/ontology/api/v1/kpis/${id}/latestKpiResult`
  );
  return response.data ?? null;
}

export interface SystemChart {
  name: string;
  displayName?: string;
  description?: string;
  [key: string]: unknown;
}

export async function listSystemCharts(): Promise<SystemChart[]> {
  const response = await apiClient.get<ApiResponse<SystemChart[]>, ApiResponse<SystemChart[]>>(
    "/ontology/api/v1/systemCharts"
  );
  return response.data ?? [];
}

export interface ReportDataRow {
  date: string;
  reportDataType: string;
  data: Record<string, unknown>;
}

export async function getReportData(
  type: string,
  range?: { dateFrom?: string; dateTo?: string }
): Promise<ReportDataRow[]> {
  const response = await apiClient.get<ApiResponse<ReportDataRow[]>, ApiResponse<ReportDataRow[]>>(
    `/ontology/api/v1/reportData/${type}`,
    { params: range }
  );
  return response.data ?? [];
}

export function generateReportData() {
  return apiClient.post("/ontology/api/v1/reportData/generate");
}

// ========== 质量定义库（testDefinitions）与 incident ==========

export interface TestDefinition {
  id: string;
  name: string;
  fullyQualifiedName: string;
  displayName?: string;
  description?: string;
  entityType?: "table" | "column";
  parameterDefinition?: { name: string; displayName?: string; optionValues?: unknown[] }[];
  [key: string]: unknown;
}

export async function listTestDefinitions(limit = 500): Promise<TestDefinition[]> {
  const response = await apiClient.get<
    OmListResponse<TestDefinition>,
    OmListResponse<TestDefinition>
  >("/ontology/api/v1/testDefinitions", { params: { limit } });
  return response.data ?? [];
}

export async function getTestCaseDefinition(fqn: string): Promise<{
  testDefinition: string;
  reference: TestDefinition | null;
}> {
  const response = await apiClient.get(`/ontology/api/v1/testCases/name/${fqn}/definition`);
  return response.data;
}

export interface Incident {
  id: string;
  stateId: string;
  caseFQN: string;
  state: "New" | "Acknowledged" | "Assigned" | "Resolved";
  assignee?: string | null;
  message?: string | null;
  updatedBy?: string | null;
  timestamp?: string | null;
}

export async function listIncidents(params?: {
  state?: string;
  limit?: number;
}): Promise<Incident[]> {
  const response = await apiClient.get<
    ApiResponse<{ incidents: Incident[] }>,
    ApiResponse<{ incidents: Incident[] }>
  >("/ontology/api/v1/testCases/resolutionStatus", { params });
  return response.data?.incidents ?? [];
}

export function createIncident(body: { caseFQN: string; assignee?: string; message?: string }) {
  return apiClient.post("/ontology/api/v1/testCases/resolutionStatus", body);
}

export async function getIncidentTimeline(stateId: string): Promise<Incident[]> {
  const response = await apiClient.get<
    ApiResponse<{ timeline: Incident[] }>,
    ApiResponse<{ timeline: Incident[] }>
  >(`/ontology/api/v1/testCases/resolutionStatus/${stateId}`);
  return response.data?.timeline ?? [];
}

export function transitionIncident(
  stateId: string,
  action: "ack" | "assign" | "resolve",
  body: { assignee?: string; message?: string }
) {
  return apiClient.put(`/ontology/api/v1/testCases/resolutionStatus/${stateId}/${action}`, body);
}
