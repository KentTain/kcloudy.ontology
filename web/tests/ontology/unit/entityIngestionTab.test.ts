/**
 * 摄取管线 tab 单元测试（C2 任务 3.4，D5 fallback 路径）
 * 服务引用过滤（service.name/fqn + sourceConfig.serviceName 兼容）/
 * 只读概览 + 运维面板跳转 focus 查询 / 最近状态 / 空态
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("@/ontology/api/catalog/pipeline", () => ({
  listIngestionPipelines: vi.fn(),
  listConnectors: vi.fn(),
}));

import { listConnectors, listIngestionPipelines } from "@/ontology/api/catalog/pipeline";
import EntityIngestionTab from "@/ontology/components/detail/EntityIngestionTab.vue";

function mountTab(props: Record<string, unknown> = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { template: "<div />" } }],
  });
  return mount(EntityIngestionTab, {
    props: {
      entityType: "databaseService",
      fqn: "postgres.prod",
      entity: { id: "s1", name: "postgres.prod" },
      ...props,
    },
    global: { plugins: [router] },
  });
}

function pipelineFixture(overrides: Record<string, unknown> = {}) {
  return {
    id: "p1",
    name: "pg_crm_daily",
    fullyQualifiedName: "postgres.prod.pg_crm_daily",
    displayName: "CRM 日常摄取",
    pipelineType: "metadata",
    service: { name: "postgres.prod" },
    sourceConfig: { config: { type: "postgres" } },
    pipelineStatuses: [{ runId: "r1", state: "success" }],
    ...overrides,
  };
}

describe("EntityIngestionTab 摄取管线 tab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listConnectors).mockResolvedValue([
      {
        name: "postgres",
        category: "database",
        extras: "postgres",
        status: "ready",
        missingDeps: [],
        installHint: "uv sync --group metadata-ingestion-postgres",
      },
    ]);
  });

  it("按 payload 服务引用过滤（service.name 命中 fqn 或实体名）", async () => {
    vi.mocked(listIngestionPipelines).mockResolvedValue([
      pipelineFixture(),
      pipelineFixture({
        id: "p2",
        name: "other_pipeline",
        fullyQualifiedName: "kafka.dev.other_pipeline",
        service: { name: "kafka.dev" },
      }),
      pipelineFixture({
        id: "p3",
        name: "by_entity_name",
        fullyQualifiedName: "postgres.prod.by_entity_name",
        service: { name: "postgres.prod" },
      }),
    ] as never);
    const wrapper = mountTab();
    await flushPromises();

    const rows = wrapper.findAll('[data-testid^="ingestion-row-"]');
    expect(rows).toHaveLength(2);
    expect(wrapper.find('[data-testid="ingestion-row-pg_crm_daily"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="ingestion-row-by_entity_name"]').exists()).toBe(true);
    expect(wrapper.text()).not.toContain("other_pipeline");
  });

  it("sourceConfig.config.serviceName 兼容 fallback 命中", async () => {
    vi.mocked(listIngestionPipelines).mockResolvedValue([
      pipelineFixture({
        service: undefined,
        sourceConfig: { config: { serviceName: "postgres.prod" } },
      }),
    ] as never);
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.findAll('[data-testid^="ingestion-row-"]')).toHaveLength(1);
  });

  it("只读概览：状态徽章 + 运维面板跳转带 focus 查询，无执行动作按钮", async () => {
    vi.mocked(listIngestionPipelines).mockResolvedValue([pipelineFixture()] as never);
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.find('[data-testid="ingestion-state-pg_crm_daily"]').text()).toBe("success");
    const link = wrapper.find('[data-testid="ingestion-open-pg_crm_daily"]');
    expect(link.attributes("href")).toBe("/ontology/pipelines?focus=postgres.prod.pg_crm_daily");
    expect(wrapper.text()).not.toContain("部署");
    expect(wrapper.text()).not.toContain("触发");
  });

  it("连接器就绪徽标按 sourceConfig.config.type 匹配台账", async () => {
    vi.mocked(listIngestionPipelines).mockResolvedValue([pipelineFixture()] as never);
    const wrapper = mountTab();
    await flushPromises();

    const badge = wrapper.find('[data-testid="connector-badge-postgres"]');
    expect(badge.exists()).toBe(true);
    expect(badge.text()).toBe("就绪");
  });

  it("台账缺失连接器徽标携带安装指引 title", async () => {
    vi.mocked(listIngestionPipelines).mockResolvedValue([pipelineFixture()] as never);
    vi.mocked(listConnectors).mockResolvedValue([
      {
        name: "postgres",
        category: "database",
        extras: "postgres",
        status: "missing",
        missingDeps: ["psycopg2"],
        installHint: "uv sync --group metadata-ingestion-postgres",
      },
    ]);
    const wrapper = mountTab();
    await flushPromises();

    const badge = wrapper.find('[data-testid="connector-badge-postgres"]');
    expect(badge.text()).toBe("缺依赖");
    expect(badge.attributes("title")).toContain("psycopg2");
  });

  it("无命中时空态引导", async () => {
    vi.mocked(listIngestionPipelines).mockResolvedValue([
      pipelineFixture({ service: { name: "kafka.dev" } }),
    ] as never);
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.find('[data-testid="ingestion-empty"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("该服务暂无关联采集任务");
  });

  it("列表加载失败时按空列表收尾", async () => {
    vi.mocked(listIngestionPipelines).mockRejectedValue(new Error("500"));
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.find('[data-testid="ingestion-empty"]').exists()).toBe(true);
  });
});
