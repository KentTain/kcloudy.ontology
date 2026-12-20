/**
 * 真机走查：存储与搜索详情页族（验收 1-6）+ 元数据与驱动器接入（验收 1-2）
 *
 * 设计：docs/designs/ONTOLOGY元数据中心存储与搜索服务详情页族的设计与实施计划.md 批 C3
 *       docs/designs/ONTOLOGY元数据中心元数据与驱动器服务详情页接入的设计与实施计划.md 批 C3
 *
 * 数据前提（走查前经 API 播种，走查后清场）：
 * - 容器 s3-main.walk_data_lake（画像：对象 1520/大小/格式×3/分区）与 s3-main.walk_empty_container（空态样本）
 * - 搜索索引 es-main.walk_orders_index（fields×3/searchTerm/boost）与 es-main.walk_empty_index（空态样本）
 * - 元数据服务 walk-atlas-sync（Atlas）；目录 sftp-docs.walk_docs_root
 */
import { expect, test } from "@playwright/test";
import { iamUserLogin } from "../../iam/e2e/fixtures";

test.describe.configure({ mode: "serial" });

const CONTAINER_FQN = "s3-main.walk_data_lake";
const BLANK_CONTAINER_FQN = "s3-main.walk_empty_container";
const INDEX_FQN = "es-main.walk_orders_index";
const BLANK_INDEX_FQN = "es-main.walk_empty_index";

test.beforeEach(async ({ page, request }) => {
  await iamUserLogin(page, request);
});

test.describe("验收 1-2：容器详情页族", () => {
  test("验收1 连接库选中存储服务：容器页签列表并点击进详情", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto("/ontology/connections?type=storages");
    await expect(page.getByTestId("connection-type-storages")).toBeVisible({ timeout: 30_000 });
    await page.getByTestId("connection-type-storages").click();
    const serviceNode = page.getByText("s3-main", { exact: true }).first();
    await expect(serviceNode).toBeVisible({ timeout: 30_000 });
    await serviceNode.click();

    const assetTab = page.getByRole("tab", { name: "容器" });
    await expect(assetTab).toBeVisible({ timeout: 30_000 });
    await assetTab.click();
    const row = page.getByRole("row", { name: /演示数据湖容器/ });
    await expect(row).toBeVisible({ timeout: 30_000 });

    await row.getByRole("button", { name: "演示数据湖容器" }).click();
    await expect(page.getByRole("tab", { name: "数据模型" })).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(CONTAINER_FQN).first()).toBeVisible();
  });

  test("验收2 容器详情：存储画像 StatCard；数据模型空态；画像缺失提示", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto(`/ontology/containers/${encodeURIComponent(CONTAINER_FQN)}`);
    await expect(page.getByRole("tab", { name: "概览" })).toBeVisible({ timeout: 30_000 });

    // 存储画像四卡
    await expect(page.getByText("对象数量").first()).toBeVisible();
    await expect(page.getByText("存储大小").first()).toBeVisible();
    await expect(page.getByText("分区").first()).toBeVisible();
    await expect(page.getByText("文件格式").first()).toBeVisible();

    // 数据模型空态（未造 dataModel）
    await page.getByRole("tab", { name: "数据模型" }).click();
    await expect(page.getByText(/暂无|空态|未携带/).first()).toBeVisible({ timeout: 15_000 });

    // 画像缺失样本：H1 提示
    await page.goto(`/ontology/containers/${encodeURIComponent(BLANK_CONTAINER_FQN)}`);
    await expect(page.getByText(/载荷未携带存储画像（H1）/).first()).toBeVisible({
      timeout: 30_000,
    });
  });
});

test.describe("验收 3-4：搜索索引详情页族", () => {
  test("验收3 连接库选中搜索服务：索引页签列表并点击进详情", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto("/ontology/connections?type=search");
    await expect(page.getByTestId("connection-type-search")).toBeVisible({ timeout: 30_000 });
    await page.getByTestId("connection-type-search").click();
    const serviceNode = page.getByText("es-main", { exact: true }).first();
    await expect(serviceNode).toBeVisible({ timeout: 30_000 });
    await serviceNode.click();

    const assetTab = page.getByRole("tab", { name: "索引" });
    await expect(assetTab).toBeVisible({ timeout: 30_000 });
    await assetTab.click();
    const row = page.getByRole("row", { name: /订单检索索引/ });
    await expect(row).toBeVisible({ timeout: 30_000 });

    await row.getByRole("button", { name: "订单检索索引" }).click();
    await expect(page.getByRole("tab", { name: "字段" })).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(INDEX_FQN).first()).toBeVisible();
  });

  test("验收4 搜索索引详情：检索调优 StatCard；字段表格；空字段空态", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto(`/ontology/search-indexes/${encodeURIComponent(INDEX_FQN)}`);
    await expect(page.getByRole("tab", { name: "概览" })).toBeVisible({ timeout: 30_000 });

    // 检索调优两卡
    await expect(page.getByText("检索字段").first()).toBeVisible();
    await expect(page.getByText("orderId,amount").first()).toBeVisible();
    await expect(page.getByText("2.5").first()).toBeVisible();

    // 字段表格×3
    await page.getByRole("tab", { name: "字段" }).click();
    await expect(page.getByText("orderId").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("KEYWORD").first()).toBeVisible();

    // 空态样本
    await page.goto(`/ontology/search-indexes/${encodeURIComponent(BLANK_INDEX_FQN)}`);
    await expect(page.getByRole("tab", { name: "字段" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("tab", { name: "字段" }).click();
    await expect(page.getByText("载荷未携带字段结构")).toBeVisible({ timeout: 15_000 });
    // 调优缺失提示
    await page.getByRole("tab", { name: "概览" }).click();
    await expect(page.getByText(/载荷未携带检索调优参数/).first()).toBeVisible({ timeout: 15_000 });
  });
});

test.describe("验收 5：双形态一致", () => {
  test("验收5 嵌入态不写路由；整页态数据一致", async ({ page }) => {
    test.setTimeout(180_000);
    // 嵌入态：连接库内树选服务 → 容器页签 → 行点击 → 右内容区切详情，URL 仍为 connections
    await page.goto("/ontology/connections?type=storages");
    await expect(page.getByTestId("connection-type-storages")).toBeVisible({ timeout: 30_000 });
    await page.getByTestId("connection-type-storages").click();
    await page.getByText("s3-main", { exact: true }).first().click();
    await page.getByRole("tab", { name: "容器" }).click({ timeout: 30_000 });
    const row = page.getByRole("row", { name: /演示数据湖容器/ });
    await expect(row).toBeVisible({ timeout: 30_000 });
    await row.getByRole("button", { name: "演示数据湖容器" }).click();
    await expect(page.getByRole("tab", { name: "数据模型" })).toBeVisible({ timeout: 30_000 });
    expect(page.url()).toContain("/ontology/connections");
    expect(page.url()).not.toContain(`/ontology/containers/${CONTAINER_FQN}`);

    // 整页态：搜索索引直达，页签与数据一致
    await page.goto(`/ontology/search-indexes/${encodeURIComponent(INDEX_FQN)}`);
    await expect(page.getByRole("tab", { name: "字段" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("tab", { name: "字段" }).click();
    await expect(page.getByText("orderId").first()).toBeVisible({ timeout: 15_000 });
  });
});

test.describe("验收 1-2（元数据与驱动器接入）", () => {
  test("验收1 元数据服务专属详情：同步资产页签说明文案", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto("/ontology/connections?type=metadata");
    await expect(page.getByTestId("connection-type-metadata")).toBeVisible({ timeout: 30_000 });
    await page.getByTestId("connection-type-metadata").click();
    const serviceNode = page.getByText("walk-atlas-sync", { exact: true }).first();
    await expect(serviceNode).toBeVisible({ timeout: 30_000 });
    await serviceNode.click();

    const assetTab = page.getByRole("tab", { name: "同步资产" });
    await expect(assetTab).toBeVisible({ timeout: 30_000 });
    await assetTab.click();
    await expect(page.getByText(/元数据服务是外部元数据平台的同步通道/).first()).toBeVisible({
      timeout: 15_000,
    });
  });

  test("验收2 驱动器服务：目录页签列表；整页态行点击跳文件库出口", async ({ page }) => {
    test.setTimeout(180_000);
    await page.goto("/ontology/connections?type=drives");
    await expect(page.getByTestId("connection-type-drives")).toBeVisible({ timeout: 30_000 });
    await page.getByTestId("connection-type-drives").click();
    const serviceNode = page.getByText("sftp-docs", { exact: true }).first();
    await expect(serviceNode).toBeVisible({ timeout: 30_000 });
    await serviceNode.click();

    const assetTab = page.getByRole("tab", { name: "目录" });
    await expect(assetTab).toBeVisible({ timeout: 30_000 });
    await assetTab.click();
    const row = page.getByRole("row", { name: /演示文档目录/ });
    await expect(row).toBeVisible({ timeout: 30_000 });

    // 嵌入态（连接库右内容区）：行点击树内选中（selectNode），URL 写 node 参数不跳页
    await row.getByRole("button", { name: "演示文档目录" }).click();
    await expect(page).toHaveURL(/node=directory::/, { timeout: 30_000 });

    // 整页态入口：行点击跳 document 文件库既有出口（H1 裁定）
    await page.goto("/ontology/settings/service/drives/sftp-docs");
    await expect(page.getByRole("tab", { name: "目录" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("tab", { name: "目录" }).click();
    const pageRow = page.getByRole("row", { name: /演示文档目录/ });
    await expect(pageRow).toBeVisible({ timeout: 30_000 });
    await pageRow.getByRole("button", { name: "演示文档目录" }).click();
    await expect(page).toHaveURL(/\/document\/libraries/, { timeout: 30_000 });
  });
});
