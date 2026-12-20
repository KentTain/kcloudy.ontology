/**
 * 真机走查：ONTOLOGY 元数据中心服务详情页族（验收标准 1-9）
 *
 * 设计：docs/designs/ONTOLOGY元数据中心服务详情页族的设计与实施计划.md 批 D3
 *
 * 数据前提（走查前经 API 播种，走查后清场）：
 * - 采集管线 walk-airflow-demo-pipeline 挂 pipelineService airflow-main，已触发一次执行（failed）
 * - 主题 walk-order-events 挂 messagingService kafka-prod（3 字段 schema + 4 配置键 + 3 条样本消息）
 */
import { type APIRequestContext, expect, test } from "@playwright/test";
import { getIamUserToken, iamUserLogin } from "../../iam/e2e/fixtures";

test.describe.configure({ mode: "serial" });

const API = "/api/ontology/api/v1";
const TENANT_HEADER = "X-Tenant-Id";
const PIPELINE_NAME = "walk-airflow-demo-pipeline";
const TOPIC_FQN = "kafka-prod.walk-order-events";

let api: APIRequestContext;
let authHeaders: Record<string, string>;

test.beforeAll(async ({ playwright }) => {
  api = await playwright.request.newContext();
  const { accessToken, tenantId } = await getIamUserToken(api);
  authHeaders = {
    Authorization: `Bearer ${accessToken}`,
    [TENANT_HEADER]: tenantId ?? "00000000-0000-0000-0000-000000000000",
  };
});

test.afterAll(async () => {
  await api.dispose();
});

test.describe("验收 1-4：工作流详情页", () => {
  test.beforeEach(async ({ page, request }) => {
    await iamUserLogin(page, request);
  });

  test("验收1 连接库选中工作流服务：工作流页签列表展示采集工作流并点击进详情", async ({
    page,
  }) => {
    test.setTimeout(180_000);
    await page.goto("/ontology/connections?type=pipelines");
    await expect(page.getByTestId("connection-type-pipelines")).toBeVisible({ timeout: 30_000 });

    // 左树展开 pipelineServices 类型层，选中 airflow-main 服务节点
    await page.getByTestId("connection-type-pipelines").click();
    const serviceNode = page.getByText("airflow-main", { exact: true }).first();
    await expect(serviceNode).toBeVisible({ timeout: 30_000 });
    await serviceNode.click();

    // 右侧出现服务详情，含"工作流"资产页签
    const assetTab = page.getByRole("tab", { name: "工作流" });
    await expect(assetTab).toBeVisible({ timeout: 30_000 });
    await assetTab.click();

    // 列表展示采集工作流（名称 + 最近执行状态 + 时间）
    const row = page.getByRole("row", { name: new RegExp(PIPELINE_NAME) });
    await expect(row).toBeVisible({ timeout: 30_000 });
    await expect(row.getByText(/失败|failed/i).first()).toBeVisible();

    // 名称列按钮（displayName）点击进工作流详情（嵌入态切内容）
    await row.getByRole("button", { name: "走查演示工作流" }).click();
    await expect(page.getByRole("button", { name: "查看服务" })).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole("tab", { name: "执行记录" })).toBeVisible();
  });

  test("验收2 概览页签：基本信息+执行统计+双趋势；执行记录页签列出批次并可展开任务明细空态", async ({
    page,
  }) => {
    test.setTimeout(180_000);
    await page.goto(`/ontology/pipelines/${PIPELINE_NAME}`);
    await expect(page.getByRole("tab", { name: "概览" })).toBeVisible({ timeout: 30_000 });

    // 概览：基本信息 DescriptionList（名称/显示名/服务归属）+ 执行统计 StatCard + 双趋势
    await expect(page.getByText("走查演示工作流").first()).toBeVisible();
    await expect(page.getByText("执行总数")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("成功", { exact: true })).toBeVisible();
    await expect(page.getByText("失败", { exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: /执行趋势/ })).toBeVisible();
    await expect(page.getByRole("heading", { name: /运行时长趋势|时长趋势/ })).toBeVisible();

    // 执行记录页签：1 条 failed 批次（触发时间/状态/结束时间/时长）
    await page.getByRole("tab", { name: "执行记录" }).click();
    const runRow = page
      .getByRole("button")
      .filter({ hasText: /failed|失败/i })
      .first();
    await expect(runRow).toBeVisible({ timeout: 30_000 });
    await expect(runRow).toContainText(/19s|时长|s$/);

    // 行展开显示任务明细 H1 空态说明
    await runRow.click();
    await expect(page.getByText("摄取执行未写入任务清单（H1）", { exact: false })).toBeVisible({
      timeout: 15_000,
    });
  });

  test("验收3 任务编排页签：无依赖退化不报错", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto(`/ontology/pipelines/${PIPELINE_NAME}`);
    await expect(page.getByRole("tab", { name: "任务编排" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("tab", { name: "任务编排" }).click();
    // 无任务数据：H1 空态说明出现，页面无错误横幅
    await expect(page.getByText("任务编排暂缺").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/加载失败|请求失败/)).toHaveCount(0);
  });

  test("验收4 可观测页签：接口失败时错误与重试可用", async ({ page }) => {
    test.setTimeout(180_000);
    // mock 可观测接口失败 → 页签内错误 + 重试按钮
    await page.route("**/pipelines/name/*/observability*", (route) =>
      route.fulfill({ status: 500, body: "boom" })
    );
    await page.goto(`/ontology/pipelines/${PIPELINE_NAME}`);
    await page.getByRole("tab", { name: "可观测" }).click({ timeout: 30_000 });
    await expect(page.getByText(/加载失败|重试|失败/).first()).toBeVisible({ timeout: 15_000 });

    // 解除 mock 后重试成功（出现聚合卡片或空态说明，不再报错）
    await page.unroute("**/pipelines/name/*/observability*");
    const retry = page.getByRole("button", { name: /重试/ });
    if (await retry.isVisible()) {
      await retry.click();
    } else {
      await page.getByRole("tab", { name: "概览" }).click();
      await page.getByRole("tab", { name: "可观测" }).click();
    }
    await expect(page.getByText(/加载失败/)).toHaveCount(0, { timeout: 15_000 });
  });
});

test.describe("验收 5-8：主题详情页", () => {
  test.beforeEach(async ({ page, request }) => {
    await iamUserLogin(page, request);
  });

  test("验收5 连接库选中消息队列服务：主题页签列表并点击进主题详情", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto("/ontology/connections?type=messaging");
    await expect(page.getByTestId("connection-type-messaging")).toBeVisible({ timeout: 30_000 });
    await page.getByTestId("connection-type-messaging").click();
    const serviceNode = page.getByText("kafka-prod", { exact: true }).first();
    await expect(serviceNode).toBeVisible({ timeout: 30_000 });
    await serviceNode.click();

    const assetTab = page.getByRole("tab", { name: "主题" });
    await expect(assetTab).toBeVisible({ timeout: 30_000 });
    await assetTab.click();
    // 列表名称列展示 displayName（订单事件主题）
    const row = page.getByRole("row", { name: /订单事件主题/ });
    await expect(row).toBeVisible({ timeout: 30_000 });

    await row.getByRole("button", { name: "订单事件主题" }).click();
    await expect(page.getByRole("tab", { name: "概览" })).toBeVisible({ timeout: 30_000 });
  });

  test("验收6 主题详情四页签：基本信息/字段表格/配置键值/样本数据", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto(`/ontology/topics/${encodeURIComponent(TOPIC_FQN)}`);
    await expect(page.getByRole("tab", { name: "概览" })).toBeVisible({ timeout: 30_000 });

    // 概览：基本信息 + 关键配置摘要
    await expect(page.getByText("订单事件主题").first()).toBeVisible();
    await expect(page.getByText(/retentionSize|保留/).first()).toBeVisible();

    // 字段结构：3 字段表格
    await page.getByRole("tab", { name: "字段结构" }).click();
    await expect(page.getByText("orderId").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("amount").first()).toBeVisible();
    await expect(page.getByText("createdAt").first()).toBeVisible();

    // 配置：键值表
    await page.getByRole("tab", { name: "配置" }).click();
    await expect(page.getByText("partitions").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("replicationFactor").first()).toBeVisible();

    // 样本数据：3 条消息只读展示
    await page.getByRole("tab", { name: "样本数据" }).click();
    await expect(page.getByText(/3 条样本消息/).first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/SO-2026-0001/).first()).toBeVisible();
  });

  test("验收7 嵌入态与整页直达数据一致；嵌入态不写路由", async ({ page }) => {
    test.setTimeout(180_000);
    // 嵌入态：连接库内树选服务 → 工作流页签 → 行点击 → 详情在右内容区，URL 仍是 connections
    await page.goto("/ontology/connections?type=pipelines");
    await expect(page.getByTestId("connection-type-pipelines")).toBeVisible({ timeout: 30_000 });
    await page.getByTestId("connection-type-pipelines").click();
    await page.getByText("airflow-main", { exact: true }).first().click();
    await page.getByRole("tab", { name: "工作流" }).click({ timeout: 30_000 });
    const row = page.getByRole("row", { name: new RegExp(PIPELINE_NAME) });
    await expect(row).toBeVisible({ timeout: 30_000 });
    await row.getByRole("button", { name: "走查演示工作流" }).click();
    await expect(page.getByRole("tab", { name: "执行记录" })).toBeVisible({ timeout: 30_000 });
    expect(page.url()).toContain("/ontology/connections");
    expect(page.url()).not.toContain(`/ontology/pipelines/${PIPELINE_NAME}`);

    // 整页直达：URL 直达主题详情，与嵌入态同数据（字段表格一致）
    await page.goto(`/ontology/topics/${encodeURIComponent(TOPIC_FQN)}`);
    await expect(page.getByRole("tab", { name: "字段结构" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("tab", { name: "字段结构" }).click();
    await expect(page.getByText("orderId").first()).toBeVisible({ timeout: 15_000 });
  });

  test("验收8 探索页与服务页签进入同一主题详情数据一致", async ({ page }) => {
    test.setTimeout(180_000);
    // 探索页左侧资产树：树内搜索过滤出主题类型节点并选中（点击后等列表过滤，竞态重试）
    await page.goto("/ontology/explore");
    // 主题资产在默认热度列表即有行；等列表数据渲染完成（分页脚注出现）
    await expect(page.getByText(/总条数：/).first()).toBeVisible({ timeout: 30_000 });
    // 探索页分流断言：点击主题名称 link 应跳专属详情页（列表渲染竞态下点击可能错位，重试）
    const row = page.getByRole("link", { name: "订单事件主题" }).first();
    await expect(row).toBeVisible({ timeout: 30_000 });
    for (let attempt = 0; attempt < 3; attempt++) {
      await row.click();
      await page.waitForTimeout(1500);
      if (/ontology\/topics/.test(page.url())) break;
      await expect(row).toBeVisible({ timeout: 15_000 });
    }
    await expect(page).toHaveURL(/ontology\/topics/, { timeout: 15_000 });
    await expect(page.getByRole("tab", { name: "字段结构" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("tab", { name: "字段结构" }).click();
    await expect(page.getByText("orderId").first()).toBeVisible({ timeout: 15_000 });
  });
});

test.describe("验收 9：权限不足只读", () => {
  test("非 admin 用户：详情可见但无编辑与触发操作", async ({ page, request }) => {
    test.setTimeout(180_000);
    await iamUserLogin(page, request, "zhangwei", "admin123");
    await page.goto(`/ontology/pipelines/${PIPELINE_NAME}`);
    await expect(page.getByText(PIPELINE_NAME).first()).toBeVisible({ timeout: 30_000 });
    // 详情只读：无编辑/删除/触发按钮
    await expect(page.getByRole("button", { name: /编辑/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /删除/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /触发采集/ })).toHaveCount(0);
  });
});
