/**
 * 真机走查：ONTOLOGY 元数据中心仪表板与模型详情页族（验收标准 1-8）
 *
 * 设计：docs/designs/ONTOLOGY元数据中心仪表板与模型详情页族的设计与实施计划.md 批 C3
 *
 * 数据前提（走查前经 API 播种，走查后清场）：
 * - 仪表板 superset.walk_sales_dashboard（charts×2）与 superset.walk_blank_dashboard（无 charts 空态样本）
 * - 模型 mlflow-main.walk_churn_model（algorithm/target/mlFeatures×2/mlHyperParameters×3）
 *   与 mlflow-main.walk_bare_model（无特征空态样本）
 */
import { expect, test } from "@playwright/test";
import { iamUserLogin } from "../../iam/e2e/fixtures";

test.describe.configure({ mode: "serial" });

const DASH_FQN = "superset.walk_sales_dashboard";
const BLANK_DASH_FQN = "superset.walk_blank_dashboard";
const MODEL_FQN = "mlflow-main.walk_churn_model";
const BARE_MODEL_FQN = "mlflow-main.walk_bare_model";

test.beforeEach(async ({ page, request }) => {
  await iamUserLogin(page, request);
});

test.describe("验收 1-2：仪表板详情页族", () => {
  test("验收1 连接库选中仪表板服务：仪表板页签列表并点击进详情", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto("/ontology/connections?type=dashboards");
    await expect(page.getByTestId("connection-type-dashboards")).toBeVisible({ timeout: 30_000 });
    await page.getByTestId("connection-type-dashboards").click();
    const serviceNode = page.getByText("superset", { exact: true }).first();
    await expect(serviceNode).toBeVisible({ timeout: 30_000 });
    await serviceNode.click();

    const assetTab = page.getByRole("tab", { name: "仪表板" });
    await expect(assetTab).toBeVisible({ timeout: 30_000 });
    await assetTab.click();
    const row = page.getByRole("row", { name: /销售看板/ });
    await expect(row).toBeVisible({ timeout: 30_000 });

    await row.getByRole("button", { name: "销售看板" }).click();
    await expect(page.getByRole("tab", { name: "图表" })).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("superset.walk_sales_dashboard").first()).toBeVisible();
  });

  test("验收2 仪表板详情：概览基本信息+图表页签表格；无图表空态说明", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto(`/ontology/dashboards/${encodeURIComponent(DASH_FQN)}`);
    await expect(page.getByRole("tab", { name: "概览" })).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("销售看板").first()).toBeVisible();

    await page.getByRole("tab", { name: "图表" }).click();
    await expect(page.getByText("月度销售额").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("BarChart").first()).toBeVisible();
    await expect(page.getByText("渠道转化率").first()).toBeVisible();

    // 空态样本：无 charts 仪表板 → H1 空态说明
    await page.goto(`/ontology/dashboards/${encodeURIComponent(BLANK_DASH_FQN)}`);
    await expect(page.getByRole("tab", { name: "图表" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("tab", { name: "图表" }).click();
    await expect(page.getByText("仪表板载荷未内嵌图表（H1）")).toBeVisible({ timeout: 15_000 });
  });
});

test.describe("验收 3-6：模型详情页族", () => {
  test("验收3 连接库选中模型服务：模型页签列表（名称+算法）并点击进详情", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto("/ontology/connections?type=ml-models");
    await expect(page.getByTestId("connection-type-ml-models")).toBeVisible({ timeout: 30_000 });
    await page.getByTestId("connection-type-ml-models").click();
    const serviceNode = page.getByText("mlflow-main", { exact: true }).first();
    await expect(serviceNode).toBeVisible({ timeout: 30_000 });
    await serviceNode.click();

    const assetTab = page.getByRole("tab", { name: "模型" });
    await expect(assetTab).toBeVisible({ timeout: 30_000 });
    await assetTab.click();
    const row = page.getByRole("row", { name: /流失预测模型/ });
    await expect(row).toBeVisible({ timeout: 30_000 });
    await expect(row.getByText(/XGBoost/i).first()).toBeVisible();

    await row.getByRole("button", { name: "流失预测模型" }).click();
    await expect(page.getByRole("button", { name: "查看服务" })).toBeVisible({ timeout: 30_000 });
  });

  test("验收4 模型详情：概览算法与预测目标+特征表格+超参键值", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto(`/ontology/mlmodels/${encodeURIComponent(MODEL_FQN)}`);
    await expect(page.getByRole("tab", { name: "概览" })).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/XGBoost/i).first()).toBeVisible();
    await expect(page.getByText("churn_label").first()).toBeVisible();

    await page.getByRole("tab", { name: "特征" }).click();
    await expect(page.getByText("tenure_months").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("monthly_spend").first()).toBeVisible();

    await page.getByRole("tab", { name: "详情" }).click();
    await expect(page.getByText("max_depth").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("learning_rate").first()).toBeVisible();
  });

  test("验收5 活动流页签：空态或变更记录，只读", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto(`/ontology/mlmodels/${encodeURIComponent(BARE_MODEL_FQN)}`);
    await expect(page.getByRole("tab", { name: "活动流" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("tab", { name: "活动流" }).click();
    // 未编辑过的模型呈空态说明
    await expect(page.getByText("暂无活动记录")).toBeVisible({ timeout: 15_000 });
    // 只读：无写操作入口
    await expect(page.getByRole("button", { name: /写活动|新增活动/ })).toHaveCount(0);
  });

  test("验收6 编辑弹窗保存生效；无写权限不显示编辑入口", async ({ page, request }) => {
    test.setTimeout(180_000);
    // admin（有写权限）：编辑弹窗改描述并保存 → 详情刷新
    await page.goto(`/ontology/mlmodels/${encodeURIComponent(MODEL_FQN)}`);
    const editButton = page.getByRole("button", { name: "编辑" });
    await expect(editButton).toBeVisible({ timeout: 30_000 });
    await editButton.click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible({ timeout: 15_000 });
    // 弹窗 open watch 异步回填初值，等回填落定再改（否则 fill 被覆盖=无变化不提交）；
    // 描述填唯一值防上轮已改同值触发「无变化不提交」
    await expect(dialog.getByPlaceholder("模型用途说明")).toHaveValue(/./, { timeout: 15_000 });
    const descInput = dialog.getByPlaceholder("模型用途说明");
    const editedDesc = `真机走查用演示模型（已编辑 ${Date.now().toString().slice(-6)}）`;
    await descInput.fill(editedDesc);
    await descInput.blur();
    await dialog.getByRole("button", { name: "保存" }).click();
    await expect(dialog).not.toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(editedDesc).first()).toBeVisible({
      timeout: 30_000,
    });

    // 编辑留痕 → 活动流页签出现变更记录
    await page.getByRole("tab", { name: "活动流" }).click();
    await expect(page.getByText(/编辑|变更|更新/).first()).toBeVisible({ timeout: 15_000 });

    // zhangwei（无写权限）：不显示编辑入口
    await iamUserLogin(page, request, "zhangwei", "admin123");
    await page.goto(`/ontology/mlmodels/${encodeURIComponent(MODEL_FQN)}`);
    await expect(page.getByText(/XGBoost/i).first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole("button", { name: "编辑" })).toHaveCount(0);
  });
});

test.describe("验收 7-8：双形态一致与空态", () => {
  test("验收7 嵌入态与整页态数据页签一致；嵌入态不写路由", async ({ page }) => {
    test.setTimeout(180_000);
    // 嵌入态：连接库树选服务 → 模型页签 → 行点击 → 右内容区切详情，URL 仍为 connections
    await page.goto("/ontology/connections?type=ml-models");
    await expect(page.getByTestId("connection-type-ml-models")).toBeVisible({ timeout: 30_000 });
    await page.getByTestId("connection-type-ml-models").click();
    await page.getByText("mlflow-main", { exact: true }).first().click();
    await page.getByRole("tab", { name: "模型" }).click({ timeout: 30_000 });
    const row = page.getByRole("row", { name: /流失预测模型/ });
    await expect(row).toBeVisible({ timeout: 30_000 });
    await row.getByRole("button", { name: "流失预测模型" }).click();
    await expect(page.getByRole("tab", { name: "特征" })).toBeVisible({ timeout: 30_000 });
    expect(page.url()).toContain("/ontology/connections");
    expect(page.url()).not.toContain(`/ontology/mlmodels/${MODEL_FQN}`);

    // 整页态：URL 直达仪表板详情，页签与数据一致
    await page.goto(`/ontology/dashboards/${encodeURIComponent(DASH_FQN)}`);
    await expect(page.getByRole("tab", { name: "图表" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("tab", { name: "图表" }).click();
    await expect(page.getByText("月度销售额").first()).toBeVisible({ timeout: 15_000 });
  });

  test("验收8 特征/图表空态不报错", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto(`/ontology/mlmodels/${encodeURIComponent(BARE_MODEL_FQN)}`);
    await expect(page.getByRole("tab", { name: "特征" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("tab", { name: "特征" }).click();
    await expect(page.getByText("模型载荷未携带特征列表")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/加载失败|请求失败/)).toHaveCount(0);
  });
});
