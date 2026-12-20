/**
 * F1 深度走查：代理页（服务详情摄取管线面）与血缘/探索操作面
 * （MI 数据接入底座化真机走查补充——非破坏性断言，不触发真实执行）
 */
import { expect, test } from "@playwright/test";
import { iamUserLogin } from "../../iam/e2e/fixtures";

test.describe.configure({ mode: "serial" });

test.describe("代理页深度走查", () => {
  test("服务详情摄取管线页签渲染", async ({ page, request }) => {
    await iamUserLogin(page, request);
    await page.goto("/ontology/settings/service/ingestionPipelines/hr-lab");
    // 详情头渲染服务名
    await expect(page.getByText("hr-lab").first()).toBeVisible({ timeout: 30_000 });
  });

  test("不存在的服务代理面呈优雅错误态", async ({ page, request }) => {
    await iamUserLogin(page, request);
    await page.goto("/ontology/settings/service/ingestionPipelines/e2e_nonexistent");
    await expect(
      page.getByText("服务详情加载失败").or(page.getByText(/不存在|加载失败/)).first()
    ).toBeVisible({ timeout: 30_000 });
  });
});

test.describe("血缘与探索操作面", () => {
  test("血缘关系页渲染操作骨架", async ({ page, request }) => {
    await iamUserLogin(page, request);
    await page.goto("/ontology/lineage");
    await expect(page.getByText("血缘关系").first()).toBeVisible({ timeout: 30_000 });
  });

  test("探索页搜索执行", async ({ page, request }) => {
    await iamUserLogin(page, request);
    await page.goto("/ontology/explore");
    const searchBox = page.getByPlaceholder("搜索名称、描述");
    await expect(searchBox).toBeVisible({ timeout: 30_000 });
    await searchBox.fill("orders");
    await page.waitForTimeout(2000);
    // 搜索执行后页面不崩溃即通过（结果集为空或命中均算）
  });
});
