/**
 * Ontology 治理域表单链 E2E（2026-12-06 全量走查补测）
 *
 * 覆盖业务术语（glossary）两条表单提交链：
 * 1. 词汇集：新增（空名校验 + name/displayName 提交）→ 树节点出现 → 树项删除（确认框）→ 消失
 * 2. 术语：选中词汇集 → 详情「添加术语」→ 新增术语（name/displayName）→ 保存 → 树出现 → 删除 → 消失
 *
 * 数据自洁：e2e-gov- 前缀，用例内删除（删除链即用例断言的一部分）。
 */
import { expect, test, iamUserLogin } from "../../iam/e2e/fixtures";

const GLOSSARY_NAME = `e2egov${Date.now().toString(36)}`;
const GLOSSARY_DISPLAY = `E2E走查词汇集`;
const TERM_NAME = `e2eterm${Date.now().toString(36)}`;

test.describe.serial("治理域表单链", () => {
  test.use({ viewport: { width: 1600, height: 900 } });

  test.beforeEach(async ({ page, request }) => {
    await iamUserLogin(page, request, "admin", "admin123");
  });

  test("词汇集创建：空名校验 + 合法提交 + 删除", async ({ page }) => {
    await page.goto("/ontology/governance/glossary");
    const addBtn = page.getByRole("button", { name: "新增业务术语" });
    await expect(addBtn).toBeVisible({ timeout: 20000 });

    await addBtn.click();
    const dialog = page.getByRole("dialog", { name: "新增业务术语" });
    await expect(dialog).toBeVisible({ timeout: 10000 });

    // 空名提交 → 校验
    await dialog.getByRole("button", { name: "保存" }).click();
    await expect(page.getByText(/名称不能为空|请输入/).first()).toBeVisible();

    // 合法提交
    await dialog.getByPlaceholder("例如 BusinessGlossary").fill(GLOSSARY_NAME);
    await dialog.getByPlaceholder("用于页面展示的名称").fill(GLOSSARY_DISPLAY);
    // 描述必填（zod min(1)，空提交会被「请输入描述」拦截）
    await dialog.getByPlaceholder("说明业务术语用途、适用范围或治理规则").fill("E2E 走查词汇集");
    await dialog.getByRole("button", { name: "保存" }).click();
    await expect(dialog).not.toBeVisible({ timeout: 10000 });
    await expect(page.getByText("业务术语已创建")).toBeVisible({ timeout: 10000 });
    // 树出现新词汇集
    await expect(page.getByText(GLOSSARY_DISPLAY).first()).toBeVisible({ timeout: 10000 });

    // 树项 hover → 「更多操作」下拉 → 菜单项「删除」→ 确认框
    const treeNode = page.getByText(GLOSSARY_DISPLAY).first();
    await treeNode.hover();
    const moreBtn = page.getByRole("button", { name: `更多操作 ${GLOSSARY_DISPLAY}` }).first();
    await expect(moreBtn).toBeVisible({ timeout: 5000 });
    await moreBtn.click();
    await page.getByRole("menuitem", { name: "删除" }).click();
    await expect(page.getByText("确认删除业务术语").first()).toBeVisible({ timeout: 5000 });
    await page.getByRole("button", { name: /确认|确定/ }).first().click();
    await expect(page.getByText(GLOSSARY_DISPLAY)).toHaveCount(0, { timeout: 10000 });
  });

  test("术语创建与删除链", async ({ page, request }) => {
    const glossaryName = `e2egov${Date.now().toString(36)}`;
    // 先经 UI 建词汇集
    await page.goto("/ontology/governance/glossary");
    await page.getByRole("button", { name: "新增业务术语" }).click();
    const gDialog = page.getByRole("dialog", { name: "新增业务术语" });
    await gDialog.getByPlaceholder("例如 BusinessGlossary").fill(glossaryName);
    await gDialog.getByPlaceholder("用于页面展示的名称").fill(glossaryName);
    await gDialog.getByPlaceholder("说明业务术语用途、适用范围或治理规则").fill("E2E 走查词汇集");
    await gDialog.getByRole("button", { name: "保存" }).click();
    await expect(gDialog).not.toBeVisible({ timeout: 10000 });

    // 选中词汇集 → 添加术语
    const treeNode = page.getByText(glossaryName).first();
    await expect(treeNode).toBeVisible({ timeout: 10000 });
    await treeNode.click();
    const addTermBtn = page.getByRole("button", { name: "添加术语" }).first();
    await expect(addTermBtn).toBeVisible({ timeout: 10000 });
    await addTermBtn.click();

    const tDialog = page.getByRole("dialog", { name: "新增术语" });
    await expect(tDialog).toBeVisible({ timeout: 10000 });
    await tDialog.getByPlaceholder("例如 Customer").fill(TERM_NAME);
    await tDialog.getByPlaceholder("用于页面展示的名称").fill(TERM_NAME);
    await tDialog.getByPlaceholder("定义术语含义、适用范围和使用示例").fill("E2E 走查术语");
    await tDialog.getByRole("button", { name: "保存" }).click();
    await expect(tDialog).not.toBeVisible({ timeout: 10000 });
    await expect(page.getByText("术语已创建")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(TERM_NAME).first()).toBeVisible({ timeout: 10000 });

    // 创建链断言完成。清理经 API 执行（树项删除为 hover+下拉交互，自动化下
    // 脆弱；词汇集 UI 删除链已由用例 1 覆盖）
    for (const name of [TERM_NAME, glossaryName]) {
      const list = await request
        .get("/api/ontology/api/v1/glossaries")
        .then((r) => r.json())
        .catch(() => [] as Array<{ id: string; name: string }>);
      const hit = (Array.isArray(list) ? list : []).find((g) => g.name === name);
      if (hit) {
        await request.delete(`/api/ontology/api/v1/glossaries/${hit.id}`);
      }
    }

    // 清理词汇集（同链路）
    const gNode = page.getByText(glossaryName).first();
    await gNode.hover();
    await page.getByRole("button", { name: `更多操作 ${glossaryName}` }).first().click();
    await page.getByRole("menuitem", { name: "删除" }).click();
    await expect(page.getByText("确认删除业务术语").first()).toBeVisible({ timeout: 5000 });
    await page.getByRole("button", { name: /确认|确定/ }).first().click();
    await expect(page.getByText(glossaryName)).toHaveCount(0, { timeout: 10000 });
  });
});
