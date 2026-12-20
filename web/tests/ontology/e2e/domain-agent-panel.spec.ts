/**
 * 15 号 T7.4 场景⑤：ontology 域嵌入面板与四维选择（全 route mock 免后端）
 *
 * E4.1 嵌入形态：ontology 全域浮动开关展开 AgentChatPanel（source="ontology"
 * 域内会话隔离 + profile="ontology-expert" 领域智能体预选）；面板内四维选择
 * 可用（知识库输入维勾选随 body.context 发送）。
 */
import { expect, test } from "@playwright/test";

/** /users/me 载荷（守卫引导链：token → userInfo + tenants + menus） */
const ME = {
  id: "user-ontology-panel-e2e",
  username: "e2e-user",
  nickname: "E2E 用户",
  tenant_id: "tenant-ontology-panel-e2e",
  roles: [],
  permissions: [],
  menus: [],
  tenants: [
    { id: "tenant-ontology-panel-e2e", name: "本体面板租户", code: "tenant-e2e", is_default: true },
  ],
};

const KB_LIST = [{ id: "kb-e2e-ont", name: "本体知识库", status: "enabled" }];

const PANEL_TURN = [
  { type: "start", messageId: "msg-ont-1" },
  { type: "text-start", id: "t-1" },
  { type: "text-delta", id: "t-1", delta: "customer 表的下游依赖是 dwd_order 表。" },
  { type: "text-end", id: "t-1" },
  { type: "finish", finishReason: "stop" },
];

/** SSE 行协议组帧（空行分帧 + [DONE] 收口） */
const sse = (chunks: unknown[]): string =>
  `${chunks.map((chunk) => `data: ${JSON.stringify(chunk)}`).join("\n\n")}\n\ndata: [DONE]\n\n`;

const json = (data: unknown): string => JSON.stringify({ code: 200, msg: "ok", data });

const captured = {
  chatBodies: [] as Record<string, unknown>[],
};

test.beforeEach(async ({ page }) => {
  captured.chatBodies = [];

  await page.addInitScript(() => {
    localStorage.setItem("token", "e2e-ontology-panel-token");
    localStorage.setItem("tenant_id", "tenant-ontology-panel-e2e");
  });

  // 兜底 mock 先注册（按 pathname 前缀谓词，glob `**/api/**` 会劫持 vite 模块脚本）
  await page.route(
    (url) => url.pathname.startsWith("/api/"),
    (route) => route.fulfill({ contentType: "application/json", body: json(null) })
  );
  await page.route("**/api/iam/console/v1/users/me", (route) =>
    route.fulfill({ contentType: "application/json", body: json(ME) })
  );
  await page.route("**/api/ai/console/v1/conversations**", (route) =>
    route.fulfill({ contentType: "application/json", body: json([]) })
  );
  await page.route("**/api/ai/console/v1/profiles", (route) =>
    route.fulfill({ contentType: "application/json", body: json([]) })
  );
  await page.route("**/api/ai/console/v1/channels/candidates*", (route) =>
    route.fulfill({ contentType: "application/json", body: json({ candidates: [] }) })
  );
  await page.route("**/api/document/console/v1/knowledge-bases*", (route) =>
    route.fulfill({ contentType: "application/json", body: json(KB_LIST) })
  );
  await page.route("**/api/ai/v1/chat-messages", async (route) => {
    captured.chatBodies.push(route.request().postDataJSON() as Record<string, unknown>);
    await route.fulfill({
      status: 200,
      headers: { "Content-Type": "text/event-stream" },
      body: sse(PANEL_TURN),
    });
  });
});

test("ontology 域面板：浮动开关 → source/profile 契约 + 四维面板选库", async ({ page }) => {
  // 术语库页（OntologyModuleLayout 全域挂面板；页面数据走兜底 mock 空态）
  await page.goto("/ontology/governance/glossary");

  // 浮动开关 → 展开面板
  await page.getByTestId("ontology-agent-fab").click();
  await expect(page.getByTestId("ontology-agent-panel")).toBeVisible();
  await expect(page.getByTestId("agent-panel-empty")).toBeVisible();

  // 面板内四维选择：勾选知识库（输入维）
  await page.getByTestId("ctx-panel-trigger").click();
  await expect(page.getByTestId("ctx-panel-content")).toBeVisible();
  await page.getByTestId("ctx-kb-option-kb-e2e-ont").click();
  await expect(page.getByTestId("ctx-panel-trigger")).toContainText("配置 1");

  // 收起面板（Esc；开着会遮挡输入区）
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("ctx-panel-content")).toBeHidden();

  // 发送 → 请求体契约：source 域内隔离 + profile 领域智能体预选 + context 选库
  await page.getByTestId("agent-panel-input").click();
  await page.getByTestId("agent-panel-input").fill("查一下 customer 表的下游依赖");
  await page.getByTestId("agent-panel-send").click();

  expect(captured.chatBodies).toHaveLength(1);
  expect(captured.chatBodies[0].source).toBe("ontology");
  expect(captured.chatBodies[0].profile).toBe("ontology-expert");
  expect(captured.chatBodies[0].context).toEqual({ knowledge_base_ids: ["kb-e2e-ont"] });

  // 回复渲染在面板内
  await expect(
    page.getByTestId("ontology-agent-panel").getByText("customer 表的下游依赖是 dwd_order 表")
  ).toBeVisible();
});
