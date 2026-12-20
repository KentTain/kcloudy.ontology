/**
 * 真机走查：ONTOLOGY 本体中心详情与映射治理增强（验收标准 1-11）
 *
 * 设计：docs/designs/ONTOLOGY本体中心详情与映射治理增强的设计与实施计划.md 批 D3
 * 走查场：smokeAppA（冒烟应用；类 WalkOrder + 属性 orderAmount 已 API 播种）
 *
 * 映射全链经 UI 操作（建→评→驳→改→采→实例生成）；规则/版本/并发/删除后历史
 * 由 API 辅助（beforeAll 播种 + 局部 request 断言）。
 */
import { type APIRequestContext, type Locator, type Page, expect, test } from "@playwright/test";
import { getIamUserToken, iamUserLogin } from "../../iam/e2e/fixtures";

test.describe.configure({ mode: "serial" });

const API = "/api/ontology/api/v1/ontology/applications/smokeAppA/workspace";
const TENANT_HEADER = "X-Tenant-Id";

/** 映射行动作 >3 个收进 RowActions 下拉：先点三点触发器再点菜单项 */
async function rowAction(page: Page, row: Locator, action: string) {
  await row.locator('button[aria-haspopup="menu"]').click();
  await page.getByRole("menuitem", { name: action }).click();
}

let api: APIRequestContext;
let authHeaders: Record<string, string>;

test.beforeAll(async ({ playwright }) => {
  api = await playwright.request.newContext();
  const { accessToken, tenantId } = await getIamUserToken(api);
  authHeaders = {
    Authorization: `Bearer ${accessToken}`,
    [TENANT_HEADER]: tenantId ?? "00000000-0000-0000-0000-000000000000",
  };

  // 清场：删除历史走查映射（多轮重跑防堆积；删除本身记修订，历史仍可查）
  const stale = (await (
    await api.get(`${API}/mappings`, { headers: authHeaders })
  ).json()) as Array<{ id: string; sourceField: string }>;
  for (const item of stale) {
    if (item.sourceField.includes("smoke_orders.order_id") || item.sourceField === "probe.probe.probe.col") {
      await api.delete(`${API}/mappings/${item.id}`, { headers: authHeaders });
    }
  }

  // 播种：METRIC 来源映射（来源校验命中分支样本）
  const props = await api.get(`${API}/properties`, { headers: authHeaders });
  const propList = (await props.json()) as Array<{ uri: string; name: string }>;
  const orderAmount = propList.find((p) => p.name === "orderAmount");
  if (!orderAmount) throw new Error("smokeAppA 缺少 orderAmount 属性（前置播种未执行）");
  const existing = await api.get(`${API}/mappings`, { headers: authHeaders });
  const mappings = (await existing.json()) as Array<{ sourceField: string }>;
  if (!mappings.some((m) => m.sourceField === "attrition_rate")) {
    const created = await api.post(`${API}/mappings`, {
      headers: authHeaders,
      data: {
        sourceField: "attrition_rate",
        targetProperty: orderAmount.uri,
        sourceType: "METRIC",
        status: "DRAFT",
      },
    });
    expect(created.ok(), "播种 METRIC 映射").toBeTruthy();
  }

  // 播种：SPARQL 规则（试运行样本）与版本快照（版本详情样本）
  const rules = await api.get(`${API}/rules`, { headers: authHeaders });
  const ruleList = (await rules.json()) as Array<{ name: string }>;
  if (!ruleList.some((r) => r.name === "walk-derive-rule")) {
    const rule = await api.post(`${API}/rules`, {
      headers: authHeaders,
      data: {
        name: "walk-derive-rule",
        language: "SPARQL",
        status: "ACTIVE",
        description: "真机走查用演示规则（走查后删除）",
        content:
          "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n" +
          "PREFIX om: <https://kcloudy.ai/ontology/resource/>\n" +
          "CONSTRUCT { ?s om:walkDerived true } WHERE { ?s rdf:type om:WalkOrder } LIMIT 10",
      },
    });
    expect(rule.ok(), `播种规则: ${await rule.text()}`).toBeTruthy();
  }
  const releases = await api.get(`${API}/releases`, { headers: authHeaders });
  const releaseList = (await releases.json()) as Array<{ version: string }>;
  if (!releaseList.some((r) => r.version === "v0.walk")) {
    const release = await api.post(`${API}/releases`, {
      headers: authHeaders,
      data: { version: "v0.walk", notes: "真机走查用版本快照（走查后删除）" },
    });
    expect(release.ok(), `播种版本: ${await release.text()}`).toBeTruthy();
    const releaseBody = (await release.json()) as { id: string };
    const approved = await api.post(`${API}/releases/${releaseBody.id}/approve`, {
      headers: authHeaders,
      data: { reviewer: "系统管理员", comment: "走查审批" },
    });
    expect(approved.ok(), "播种版本审批").toBeTruthy();
  }
});

test.afterAll(async () => {
  await api.dispose();
});

test.describe("验收 1-2：映射新建与采纳", () => {
  test.beforeEach(async ({ page, request }) => {
    await iamUserLogin(page, request);
  });

  test("验收1 新建映射：状态下拉仅草稿/评审中，草稿详情显示创建人", async ({ page }) => {
    test.setTimeout(240_000);
    await page.goto("/ontology/console/mappings");
    await expect(page.getByRole("button", { name: "新建映射" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("button", { name: "新建映射" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible({ timeout: 15_000 });

    // 状态下拉收敛：仅 草稿/评审中
    await dialog.getByRole("combobox").nth(1).click();
    const listbox = page.getByRole("listbox");
    await expect(listbox).toBeVisible({ timeout: 10_000 });
    await expect(listbox.getByRole("option", { name: "草稿" })).toBeVisible();
    await expect(listbox.getByRole("option", { name: "评审中" })).toBeVisible();
    await expect(listbox.getByRole("option", { name: "已采纳" })).toHaveCount(0);
    await expect(listbox.getByRole("option", { name: "已驳回" })).toHaveCount(0);
    await page.keyboard.press("Escape");

    // 填源字段与目标属性后提交
    await dialog.getByPlaceholder("例如 db.schema.table.column").fill(
      "smoke-pg.smoke_db.public.smoke_orders.order_id"
    );
    await dialog.getByRole("combobox").first().click();
    await page.getByRole("option", { name: /订单金额/ }).click();
    await dialog.getByRole("button", { name: /保存|创建/ }).click();
    await expect(dialog).not.toBeVisible({ timeout: 30_000 });

    // 列表出现草稿行
    await expect(page.getByRole("row", { name: /smoke_orders\.order_id/ }).first()).toBeVisible({
      timeout: 30_000,
    });
  });

  test("验收1+6 详情抽屉：创建人/时间、目标属性分区、来源字段缺失提示", async ({ page }) => {
    test.setTimeout(240_000);
    await page.goto("/ontology/console/mappings");
    const row = page.getByRole("row", { name: /smoke_orders\.order_id/ }).first();
    await expect(row).toBeVisible({ timeout: 30_000 });
    await row.getByRole("button", { name: "查看详情" }).click();

    const drawer = page.getByRole("dialog");
    await expect(drawer).toBeVisible({ timeout: 15_000 });
    // 基础信息 + 审核信息（创建人经 API 记录请求身份=用户 UUID，非「未记录」）
    await expect(drawer.getByText("基础信息")).toBeVisible();
    const drawerText = await drawer.innerText();
    expect(drawerText).toMatch(/创建人\s*\n\s*[0-9a-f-]{20,}/);
    // 目标属性分区（属性显示名 + 定义域）
    await expect(drawer.getByText("目标属性").first()).toBeVisible();
    await expect(drawer.getByText("订单金额").first()).toBeVisible();
    // 来源字段校验：om_asset_entity 无该表资产 → 缺失提示（后端 hint 文案）
    await expect(drawer.getByText(/未找到|未能核对|来源字段不存在/).first()).toBeVisible();
  });
});

test.describe("验收 2-4：审核动作与状态流转", () => {
  test.beforeEach(async ({ page, request }) => {
    await iamUserLogin(page, request);
  });

  test("验收2 采纳评审中映射：状态已采纳+审核人/时间", async ({ page }) => {
    test.setTimeout(240_000);
    await page.goto("/ontology/console/mappings");
    const row = page.getByRole("row", { name: /smoke_orders\.order_id/ }).first();
    await expect(row).toBeVisible({ timeout: 30_000 });
    // 编辑映射：状态切评审中
    await rowAction(page, row, "编辑");
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible({ timeout: 15_000 });
    await dialog.getByRole("combobox").nth(1).click();
    await page.getByRole("option", { name: "评审中" }).click();
    await dialog.getByRole("button", { name: /保存/ }).click();
    await expect(dialog).not.toBeVisible({ timeout: 30_000 });

    // 采纳（意见可选）
    await rowAction(page, row, "采纳");
    const reviewDialog = page.getByRole("dialog");
    await expect(reviewDialog.getByText("采纳映射")).toBeVisible({ timeout: 15_000 });
    await reviewDialog.getByRole("button", { name: "确认采纳" }).click();
    await expect(reviewDialog).not.toBeVisible({ timeout: 30_000 });

    // 行状态已采纳 + 详情显示审核人（审核记录请求身份=用户 UUID）
    await expect(page.getByText(/已采纳/).first()).toBeVisible({ timeout: 30_000 });
    await row.getByRole("button", { name: "查看详情" }).click();
    const drawer = page.getByRole("dialog");
    await expect(drawer).toBeVisible({ timeout: 15_000 });
    await expect(drawer.getByText("基础信息")).toBeVisible({ timeout: 15_000 });
    const drawerText = await drawer.innerText();
    expect(drawerText).toMatch(/审核人\s*\n\s*[0-9a-f-]{20,}/);
    expect(drawerText).toMatch(/审核时间\s*\n\s*\d{4}\//);
  });

  test("验收4 编辑已采纳映射：默认评审中+修订历史新增编辑记录", async ({ page }) => {
    test.setTimeout(240_000);
    await page.goto("/ontology/console/mappings");
    const row = page.getByRole("row", { name: /smoke_orders\.order_id/ }).first();
    await expect(row).toBeVisible({ timeout: 30_000 });
    await rowAction(page, row, "编辑");
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible({ timeout: 15_000 });
    // 已采纳映射再编辑默认回「评审中」（重新过审）——B6 钉记：Reka SelectValue
    // 文本不可断言，改提交契约：不改状态直接保存，落库状态应为评审中
    await dialog.getByRole("button", { name: /保存/ }).click();
    await expect(dialog).not.toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/评审中/).first()).toBeVisible({ timeout: 30_000 });

    // 详情抽屉修订历史含编辑记录
    await row.getByRole("button", { name: "查看详情" }).click();
    const drawer = page.getByRole("dialog");
    await expect(drawer.getByText("修订历史")).toBeVisible({ timeout: 15_000 });
    await expect(drawer.getByText(/编辑/).first()).toBeVisible();
  });

  test("验收3 驳回必填意见→已驳回→再编辑可回评审中", async ({ page }) => {
    test.setTimeout(240_000);
    await page.goto("/ontology/console/mappings");
    const row = page.getByRole("row", { name: /smoke_orders\.order_id/ }).first();
    await expect(row).toBeVisible({ timeout: 30_000 });

    // 评审中映射执行驳回：不填意见被拒
    await rowAction(page, row, "驳回");
    const reviewDialog = page.getByRole("dialog");
    await expect(reviewDialog.getByText("驳回映射")).toBeVisible({ timeout: 15_000 });
    await reviewDialog.getByRole("button", { name: "确认驳回" }).click();
    await expect(reviewDialog.getByText(/驳回必须填写|必填/).first()).toBeVisible({ timeout: 15_000 });

    // 填写意见后驳回成功
    await reviewDialog.getByPlaceholder("请填写驳回原因").fill("源字段定位不精确，请核对列名");
    await reviewDialog.getByRole("button", { name: "确认驳回" }).click();
    await expect(reviewDialog).not.toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/已驳回/).first()).toBeVisible({ timeout: 30_000 });

    // 详情抽屉显示驳回意见
    await row.getByRole("button", { name: "查看详情" }).click();
    const drawer = page.getByRole("dialog");
    await expect(drawer.getByText("源字段定位不精确，请核对列名").first()).toBeVisible({
      timeout: 15_000,
    });
    await page.keyboard.press("Escape");

    // 再编辑提交 → 评审中 → 可被采纳
    await rowAction(page, row, "编辑");
    const editDialog = page.getByRole("dialog");
    await expect(editDialog).toBeVisible({ timeout: 15_000 });
    await editDialog.getByRole("button", { name: /保存/ }).click();
    await expect(editDialog).not.toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/评审中/).first()).toBeVisible({ timeout: 30_000 });
  });
});

test.describe("验收 5-8：并发、生成与详情", () => {
  test.beforeEach(async ({ page, request }) => {
    await iamUserLogin(page, request);
  });

  test("验收6 METRIC 来源校验命中分支（播种映射详情）", async ({ page }) => {
    test.setTimeout(240_000);
    await page.goto("/ontology/console/mappings");
    const row = page.getByRole("row", { name: /attrition_rate/ }).first();
    await expect(row).toBeVisible({ timeout: 30_000 });
    await row.getByRole("button", { name: "查看详情" }).click();
    const drawer = page.getByRole("dialog");
    await expect(drawer).toBeVisible({ timeout: 15_000 });
    await expect(drawer.getByText(/来源字段已核对/).first()).toBeVisible({ timeout: 15_000 });
    await expect(drawer.getByText(/attrition_rate/).first()).toBeVisible();
  });

  test("验收2+8 实例批量生成使用已采纳映射；实例详情弹窗", async ({ page }) => {
    test.setTimeout(240_000);
    // 先把走查映射采纳（状态鲁棒：已采纳则跳过审核步骤）
    await page.goto("/ontology/console/mappings");
    const row = page.getByRole("row", { name: /smoke_orders\.order_id/ }).first();
    await expect(row).toBeVisible({ timeout: 30_000 });
    if (!(await row.getByText(/已采纳/).isVisible())) {
      await rowAction(page, row, "采纳");
      const reviewDialog = page.getByRole("dialog");
      await expect(reviewDialog.getByText("采纳映射")).toBeVisible({ timeout: 15_000 });
      await reviewDialog.getByRole("button", { name: "确认采纳" }).click();
      await expect(reviewDialog).not.toBeVisible({ timeout: 30_000 });
    }

    // 实例批量生成（API：对象类型 WalkOrder + 源表行；业务键唯一防历史残留跳过）
    const props = await api.get(`${API}/properties`, { headers: authHeaders });
    const propList = (await props.json()) as Array<{ uri: string; name: string }>;
    const orderAmount = propList.find((p) => p.name === "orderAmount")!;
    const classes = await api.get(`${API}/classes`, { headers: authHeaders });
    const classList = (await classes.json()) as Array<{ id: string; name: string }>;
    const walkOrder = classList.find((c) => c.name === "WalkOrder")!;
    const bizKey = `SO-${Date.now().toString().slice(-8)}`;
    const generated = await api.post(`${API}/individuals/generate`, {
      headers: authHeaders,
      data: {
        class: walkOrder.id,
        rows: [
          // sourceField 键供映射取值；order_id 键供 businessKeyField 取业务键
          { "smoke-pg.smoke_db.public.smoke_orders.order_id": bizKey, order_id: bizKey },
        ],
        businessKeyField: "order_id",
        sourceSystem: "smoke-pg",
        mappings: [
          {
            sourceField: "smoke-pg.smoke_db.public.smoke_orders.order_id",
            targetProperty: orderAmount.uri,
          },
        ],
      },
    });
    expect(generated.ok(), `实例生成: ${await generated.text()}`).toBeTruthy();

    // 实例工厂：详情弹窗（名称/业务键/对象类型/属性键值表/折叠原始数据）
    await page.goto("/ontology/console/individuals");
    const indRow = page.getByRole("row", { name: bizKey }).first();
    await expect(indRow).toBeVisible({ timeout: 30_000 });
    await indRow.getByRole("button", { name: "查看详情" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible({ timeout: 15_000 });
    await expect(dialog.getByText(bizKey).first()).toBeVisible();
    await expect(dialog.getByText(/订单金额|orderAmount/).first()).toBeVisible();
  });

  test("验收5 并发编辑：后提交方收到版本冲突", async () => {
    test.setTimeout(120_000);
    const mappings = (await (
      await api.get(`${API}/mappings`, { headers: authHeaders })
    ).json()) as Array<{
      id: string;
      version: number;
      sourceField: string;
      targetProperty: string;
      status: string;
    }>;
    let target = mappings.find((m) => m.sourceField.includes("smoke_orders.order_id"));
    if (!target) {
      // 单跑兜底：清场后无走查映射则建一条
      const props = await api.get(`${API}/properties`, { headers: authHeaders });
      const propList = (await props.json()) as Array<{ uri: string; name: string }>;
      const orderAmount = propList.find((p) => p.name === "orderAmount")!;
      const created = await api.post(`${API}/mappings`, {
        headers: authHeaders,
        data: {
          sourceField: "smoke-pg.smoke_db.public.smoke_orders.order_id",
          targetProperty: orderAmount.uri,
          status: "DRAFT",
        },
      });
      expect(created.ok(), "兜底建映射").toBeTruthy();
      const createdBody = (await created.json()) as typeof target & { version: number };
      target = createdBody;
    }
    // 先提交方成功（PUT 契约须带必填 targetProperty；状态取当前值免状态漂移）
    const first = await api.put(`${API}/mappings/${target.id}`, {
      headers: authHeaders,
      data: {
        sourceField: target.sourceField,
        targetProperty: target.targetProperty,
        status: target.status,
        confidence: 0.9,
        expectedVersion: target.version,
      },
    });
    expect(first.status(), `先提交方成功: ${await first.text()}`).toBe(200);
    // 后提交方带旧版本 → 冲突拒绝
    const second = await api.put(`${API}/mappings/${target.id}`, {
      headers: authHeaders,
      data: {
        sourceField: target.sourceField,
        targetProperty: target.targetProperty,
        status: target.status,
        confidence: 0.8,
        expectedVersion: target.version,
      },
    });
    expect(second.status(), "后提交方版本冲突").toBe(409);
  });

  test("验收7 修订历史倒序+展开快照；删除后历史仍可查", async ({ page }) => {
    test.setTimeout(240_000);
    // UI：详情抽屉修订历史按版本倒序 + 展开快照（用 METRIC 播种映射行，删除验证不针对它）
    await iamUserLogin(page, page.request);
    await page.goto("/ontology/console/mappings");
    const row = page.getByRole("row", { name: /attrition_rate/ }).first();
    await expect(row).toBeVisible({ timeout: 30_000 });
    await row.getByRole("button", { name: "查看详情" }).click();
    const drawer = page.getByRole("dialog");
    await expect(drawer.getByText("修订历史")).toBeVisible({ timeout: 15_000 });
    // 修订历史行按钮展开快照（限定修订列表区，防命中抽屉头部「编辑」入口）
    const revisionRow = drawer
      .getByTestId("mapping-revision-list")
      .getByRole("button")
      .first();
    await revisionRow.click();
    await expect(drawer.getByText(/"sourceField"/).first()).toBeVisible({
      timeout: 15_000,
    });

    // API：删除映射后修订历史仍可查
    const mappings = (await (
      await api.get(`${API}/mappings`, { headers: authHeaders })
    ).json()) as Array<{ id: string; sourceField: string; uri?: string }>;
    const met = mappings.find((m) => m.sourceField === "attrition_rate");
    if (met) {
      const deleted = await api.delete(`${API}/mappings/${met.id}`, { headers: authHeaders });
      expect(deleted.ok(), "删除映射").toBeTruthy();
      const revs = await api.get(`${API}/mappings/${met.id}/revisions`, { headers: authHeaders });
      expect(revs.ok(), "删除后修订历史可查").toBeTruthy();
      const revList = (await revs.json()) as Array<{ action: string; revisionNo: number }>;
      expect(revList.length, "删除映射仍保留修订").toBeGreaterThan(0);
      expect(revList[0]!.revisionNo).toBeGreaterThanOrEqual(revList[revList.length - 1]!.revisionNo);
    }
  });
});

test.describe("验收 9-11：规则报告与版本详情", () => {
  test.beforeEach(async ({ page, request }) => {
    await iamUserLogin(page, request);
  });

  test("验收9 规则试运行报告弹窗：摘要+两页签+下载", async ({ page }) => {
    test.setTimeout(240_000);
    await page.goto("/ontology/console/rules");
    const ruleItem = page.getByText("walk-derive-rule").first();
    await expect(ruleItem).toBeVisible({ timeout: 30_000 });
    await ruleItem.click();
    await page.getByTestId("storage-dryrun").click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible({ timeout: 30_000 });
    await expect(dialog.getByText(/试运行报告/)).toBeVisible();
    // 两页签切换
    await expect(dialog.getByTestId("rule-report-tab-table")).toBeVisible();
    await dialog.getByTestId("rule-report-tab-raw").click();
    await expect(dialog.getByText(/\{/).first()).toBeVisible({ timeout: 15_000 });
    await dialog.getByTestId("rule-report-tab-table").click();
    // 下载按钮可用（报告已返回）
    const downloadButton = dialog.getByRole("button", { name: "下载完整报告" });
    await expect(downloadButton).toBeEnabled();
    const download = page.waitForEvent("download");
    await downloadButton.click();
    expect((await download).suggestedFilename()).toMatch(/\.json$/);
  });

  test("验收10 规则执行失败：弹窗显示错误不保留旧结果", async ({ page }) => {
    test.setTimeout(240_000);
    await page.goto("/ontology/console/rules");
    const ruleItem = page.getByText("walk-derive-rule").first();
    await expect(ruleItem).toBeVisible({ timeout: 30_000 });
    await ruleItem.click();
    // mock 执行接口 500
    await page.route("**/rules/*/execute*", (route) =>
      route.fulfill({ status: 500, body: "boom" })
    );
    await page.getByTestId("storage-execute").click();
    // confirm 弹窗（执行写入需确认）
    const confirmDialog = page.getByRole("alertdialog").or(page.getByRole("dialog"));
    const confirmButton = confirmDialog.getByRole("button", { name: /确定|执行|确认/ }).first();
    if (await confirmButton.isVisible({ timeout: 5000 }).catch(() => false)) {
      await confirmButton.click();
    }
    // 报告弹窗展示错误
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible({ timeout: 30_000 });
    await expect(dialog.getByText(/失败|boom|错误/).first()).toBeVisible();
    // 下载禁用
    await expect(dialog.getByRole("button", { name: "下载完整报告" })).toBeDisabled();
  });

  test("验收11 版本详情：审核人+操作记录+校验链", async ({ page }) => {
    test.setTimeout(240_000);
    await page.goto("/ontology/console/releases");
    const row = page.getByRole("row", { name: /v0\.walk\b/ }).first();
    await expect(row).toBeVisible({ timeout: 30_000 });
    await row.getByRole("button", { name: "详情" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible({ timeout: 15_000 });
    await expect(dialog.getByText("快照三元组数")).toBeVisible();
    await expect(dialog.getByText(/系统管理员/).first()).toBeVisible();
    await expect(dialog.getByText("操作记录").first()).toBeVisible();
    // 校验链：未校验 → 发起校验 → RDF 与 SHACL 结论
    await expect(dialog.getByText("未校验")).toBeVisible({ timeout: 15_000 });
    await dialog.getByRole("button", { name: "发起校验" }).click();
    await expect(dialog.getByText(/RDF 校验(通过|未通过)/).first()).toBeVisible({ timeout: 30_000 });
    await expect(dialog.getByText(/SHACL|违规/).first()).toBeVisible();
  });
});
