/**
 * 三期子域页面单元测试（三期 7.4）：
 * 告警/模板/KPI/incident/定义库 + 洞察页升级（overview 兼容）。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("@/ontology/api/catalog/subdomains", () => ({
  listEventSubscriptions: vi.fn(async () => []),
  listSubscriptionStatuses: vi.fn(async () => [
    {
      subscriptionId: "sub1",
      name: "entity_change_hook",
      enabled: true,
      destinations: [{ type: "webhook", url: "https://example.com/hook" }],
      processedCount: 3,
      failedCount: 1,
      deadCount: 0,
      lastDeliveryAt: "2026-09-26T10:00:00+00:00",
    },
  ]),
  getSubscriptionStatus: vi.fn(),
  listSubscriptionEvents: vi.fn(async (_id: string, kind: string) =>
    kind === "processedEvents"
      ? [{ id: "d1", entityFQN: "pg.crm.public.orders", status: "success" }]
      : [{ id: "d2", entityFQN: "pg.crm.public.users", status: "dead", lastError: "boom" }]
  ),
  testDestination: vi.fn(async () => ({ success: true })),
  listNotificationTemplates: vi.fn(async () => [
    {
      id: "t1",
      name: "entity_change_notice",
      fullyQualifiedName: "entity_change_notice",
      displayName: "实体变更通知",
      templateBody: "[{{ eventType }}] {{ entityFQN }}",
      isDefault: true,
    },
  ]),
  createNotificationTemplate: vi.fn(),
  updateNotificationTemplate: vi.fn(),
  resetNotificationTemplate: vi.fn(),
  validateTemplate: vi.fn(),
  renderTemplate: vi.fn(async () => ({
    code: 200,
    data: { rendered: "[entityUpdated] pg.crm.public.orders" },
  })),
  listKpis: vi.fn(async () => [
    {
      id: "k1",
      name: "asset_growth",
      fullyQualifiedName: "asset_growth",
      displayName: "资产增长",
      metric: "totalAssets",
      targetValue: 100,
      direction: "atLeast",
    },
  ]),
  createKpi: vi.fn(),
  updateKpi: vi.fn(),
  listInsightCharts: vi.fn(async () => []),
  aggregateChart: vi.fn(),
  getLatestKpiResult: vi.fn(async () => ({
    id: "r1",
    value: 120,
    targetValue: 100,
    metTarget: true,
    producedAt: "2026-09-26T08:00:00+00:00",
  })),
  listSystemCharts: vi.fn(async () => [
    { name: "totalAssets", displayName: "资产总量", value: 42 },
  ]),
  getReportData: vi.fn(async () => [
    { date: "2026-09-25", reportDataType: "asset_overview", data: { totalAssets: 41 } },
    { date: "2026-09-26", reportDataType: "asset_overview", data: { totalAssets: 42 } },
  ]),
  generateReportData: vi.fn(),
  listTestDefinitions: vi.fn(async () => [
    {
      id: "td1",
      name: "columnValueLengthsToBeBetween",
      fullyQualifiedName: "columnValueLengthsToBeBetween",
      displayName: "列值长度界内",
      entityType: "column",
      description: "列值长度在指定区间",
      parameterDefinition: [{ name: "minLength" }, { name: "maxLength" }],
    },
  ]),
  getTestCaseDefinition: vi.fn(),
  listIncidents: vi.fn(async () => [
    {
      id: "i1",
      stateId: "sid-1",
      caseFQN: "svc.db.schema.case_not_null",
      state: "New",
      assignee: null,
      timestamp: "2026-09-26T09:00:00+00:00",
    },
  ]),
  createIncident: vi.fn(),
  getIncidentTimeline: vi.fn(async () => [
    {
      id: "i1",
      stateId: "sid-1",
      caseFQN: "svc.db.schema.case_not_null",
      state: "New",
      assignee: null,
    },
  ]),
  transitionIncident: vi.fn(),
}));

vi.mock("@/ontology/api/quality/quality", async () => {
  const actual = await vi.importActual("@/ontology/api/quality/quality");
  return { ...actual, getInsightsOverview: vi.fn() };
});

vi.mock("@/framework/utils/feedback", async () => {
  const actual = await vi.importActual("@/framework/utils/feedback");
  return { ...actual, confirmAction: vi.fn(async () => true) };
});

import { renderTemplate } from "@/ontology/api/catalog/subdomains";
import NotificationTemplatesPage from "@/ontology/pages/quality/NotificationTemplatesPage.vue";

function _mount(component: unknown) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/", component: { template: "<div/>" } }],
  });
  return mount(component as never, { global: { plugins: [createPinia(), router] } });
}

describe("NotificationTemplatesPage 通知模板页", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("渲染模板列表（默认标记）", async () => {
    const wrapper = _mount(NotificationTemplatesPage);
    await flushPromises();
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("通知模板");
    const page = wrapper.vm as unknown as { templates: { isDefault?: boolean }[] };
    expect(page.templates[0].isDefault).toBe(true);
  });

  it("渲染预览回填 rendered 输出", async () => {
    const wrapper = _mount(NotificationTemplatesPage);
    await flushPromises();
    const page = wrapper.vm as unknown as {
      openEditor: (template?: unknown) => void;
      handlePreview: () => Promise<void>;
      rendered: string;
    };
    page.openEditor();
    await page.handlePreview();
    expect(renderTemplate).toHaveBeenCalled();
    expect(page.rendered).toContain("entityUpdated");
  });
});
