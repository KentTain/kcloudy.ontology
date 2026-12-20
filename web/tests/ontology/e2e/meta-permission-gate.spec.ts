/**
 * meta 权限改码回归钉测（MI 数据接入底座化批 C5/D）
 *
 * 连接库服务族页面写门禁经 resolveOmPermissions 按声明模块解析
 * （service/pipeline → meta:*，其余 → ontology:*）。本用例钉死：
 * admin（sysAdmin 全码）在连接库 messaging 页签可见「添加新服务」按钮
 * ——修复前 adapter 仍判 ontology:service:write 导致按钮消失（批 C5
 * 漏网模板串，2026-12-19 真机走查发现并修复）。
 */
import { expect, test } from "@playwright/test";
import { iamUserLogin } from "../../iam/e2e/fixtures";

test.describe.configure({ mode: "serial" });

test("连接库服务族写门禁：admin 可见添加新服务按钮（meta 改码回归）", async ({
  page,
  request,
}) => {
  await iamUserLogin(page, request);

  await page.goto("/ontology/connections?type=messaging");
  const addButton = page.getByRole("button", { name: "添加新服务" });
  await expect(addButton).toBeVisible({ timeout: 30_000 });
  await expect(addButton).toBeEnabled();

  // 服务表格渲染（读面）——tenant 内既有种子服务或空态列表结构在位
  await expect(page.getByRole("table").first()).toBeVisible({ timeout: 15_000 });
});
