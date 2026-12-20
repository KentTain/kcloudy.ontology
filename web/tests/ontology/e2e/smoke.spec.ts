/**
 * Ontology 模块冒烟测试（元数据单中心 + 模块标签三级 IA，2026-11-02 对齐 module.py）
 *
 * 测试场景：
 * 1. 菜单遍历测试 - URL 直达访问菜单树全部 Ontology 页面路径与应用详情子视图
 * 2. 页面基础渲染验证 - 关键锚点可见、内容可见
 * 3. 旧路径 redirect 兼容 - 存量书签路径全部落位新 IA
 * 4. 探索页搜索交互
 * 5. 全页面遍历无控制台错误
 * 6. 侧栏菜单点击全走查 - 真实展开侧栏分组并逐叶点击，断言路由与页面锚点
 *
 * IA 说明（2026-11-02 去壳）：原双中心拆除——「本体中心→本体应用」入口迁
 * 资源中心「本体库」（document.ontology-library，页面路由仍在 /ontology/console）；
 * 「元数据中心」壳删除，9 个顶级（概览/探索/血缘/采集任务/洞察 5 直达叶 +
 * 市场/治理/观测 3 分组 + 自定义属性）挂模块标签「元数据」组下：
 * 直达叶为组内二级按钮，市场/治理/观测 3 分组为组内折叠项、其子叶为三级
 * menu-sub-button（ontology 不在 _LABELLESS_MODULES）。
 * 应用详情 IA 不变（工作区 11 叶在详情侧栏）。旧路径一律 redirect 保书签。
 *
 * 注：Alon 迁移页面（pages/om/）不携带 data-testid，锚点改用语义选择器：
 * heading=中文页标题（getByRole heading exact）、placeholder=常驻输入框占位文本；
 * 本项目保留面（tasks/notification-templates）仍可用 page-title testid，
 * 统一收敛为 heading 锚点以保持同构。
 */
import { expect, type Locator, type Page, test } from "@playwright/test";
import {
  captureConsoleErrors,
  iamUserLogin,
  verifyPageHasContent,
  waitForSkeletonGone,
} from "../../iam/e2e/fixtures";

// ============================================================================
// 测试场景配置
// ============================================================================

/** 页面锚点：heading=精确标题（level 可选，消歧同名标题）；headingContains=子串标题（动态前缀）；placeholder=输入框占位文本；aside=详情导航侧栏名 */
interface PageAnchor {
  heading?: string;
  headingContains?: string;
  level?: number;
  placeholder?: string;
  aside?: string;
}

/**
 * 全部页面路径与关键锚点（元数据单中心 IA：菜单 16 叶 + 资源中心「本体库」叶 +
 * 应用详情子视图直达 + 连接库/通知模板等树外页，与 module.py get_module_definition()
 * 菜单叶及 application-detail-menu.ts 子视图同源）。详情直达固定虚拟默认应用 default。
 */
const ONTOLOGY_PAGES: Array<{ path: string; anchor: PageAnchor }> = [
  // ── 本体库（菜单入口在资源中心，页面路由仍在本模块 + 应用详情子视图直达）──
  { path: "/ontology/console/applications", anchor: { heading: "本体应用", level: 1 } },
  // 总览（本体库并入，批 A4）：h1 为应用 displayName（动态），用详情导航侧栏锚定
  {
    path: "/ontology/console/applications/default/dashboard",
    anchor: { aside: "本体应用详情导航" },
  },
  // 工作区与推理治理子视图（原 console 页面迁详情布局，OntologyPage h1 保留）
  {
    path: "/ontology/console/applications/default/modeling",
    anchor: { heading: "可视化建模（TBox）", level: 1 },
  },
  {
    path: "/ontology/console/applications/default/concepts",
    anchor: { heading: "SKOS 概念", level: 1 },
  },
  {
    path: "/ontology/console/applications/default/mappings",
    anchor: { heading: "映射与推荐", level: 1 },
  },
  {
    path: "/ontology/console/applications/default/individuals",
    anchor: { heading: "Individual 实例", level: 1 },
  },
  {
    path: "/ontology/console/applications/default/rules",
    anchor: { heading: "规则与推理", level: 1 },
  },
  {
    path: "/ontology/console/applications/default/quality",
    anchor: { heading: "质量与合规", level: 1 },
  },
  {
    path: "/ontology/console/applications/default/jobs",
    anchor: { heading: "异步任务中心", level: 1 },
  },
  {
    path: "/ontology/console/applications/default/competency-questions",
    anchor: { heading: "能力问题 · CQ", level: 1 },
  },
  {
    path: "/ontology/console/applications/default/releases",
    anchor: { heading: "版本发布", level: 1 },
  },
  {
    path: "/ontology/console/applications/default/semantic",
    anchor: { heading: "语义服务", level: 1 },
  },
  // ── 元数据单中心（直达叶）──
  { path: "/ontology/my-data", anchor: { heading: "数据概览" } },
  { path: "/ontology/explore", anchor: { placeholder: "搜索名称、描述" } },
  { path: "/ontology/lineage", anchor: { headingContains: "血缘关系" } },
  { path: "/ontology/ingestion-tasks", anchor: { heading: "采集任务" } },
  // index 页内 redirect 至 data-insights/data-assets，URL 断言按前缀包含；
  // 批 H2 恢复后的洞察页无 h1 页头，用侧导航 h2「洞察」锚定
  { path: "/ontology/data-insights", anchor: { heading: "洞察", level: 2 } },
  // ── 元数据单中心（观测/市场/治理分组叶 + 连接库 + 树内子页）──
  { path: "/ontology/observability/data-quality", anchor: { heading: "数据质控" } },
  { path: "/ontology/observability/incident-manager", anchor: { heading: "质量问题" } },
  { path: "/ontology/observability/alerts", anchor: { heading: "订阅通知" } },
  { path: "/ontology/observability/test-library", anchor: { heading: "测试库" } },
  { path: "/ontology/data-marketplace/domains", anchor: { heading: "数据市场-域" } },
  // 左右分栏页（8730986fc）后 h1 为「数据产品详情」（未选产品时的空态标题）
  { path: "/ontology/data-marketplace/data-product", anchor: { heading: "数据产品详情" } },
  { path: "/ontology/governance/categories", anchor: { heading: "分类" } },
  // 术语库页 h1 与侧导航 h2 同名，锚定 h1
  { path: "/ontology/governance/glossary", anchor: { heading: "业务术语", level: 1 } },
  // 指标页 h1 为「业务指标」
  { path: "/ontology/governance/metrics", anchor: { heading: "业务指标", level: 1 } },
  { path: "/ontology/tasks", anchor: { heading: "任务", level: 2 } },
  // 配置中心退役落点（批 A2）：数据表自定义属性页
  { path: "/ontology/custom-properties/table", anchor: { heading: "数据表" } },
  // 服务列表迁连接库（批 A2）
  { path: "/ontology/connections", anchor: { heading: "连接库" } },
  // 树内子页，不占菜单叶，保留直达覆盖
  { path: "/ontology/notification-templates", anchor: { heading: "通知模板" } },
];

/** 旧路径 → 新 IA 落位（存量书签兼容契约：旧路径不删一律 redirect）。
 * 工作区旧平铺路径链式 redirect 落 default 应用详情子视图（currentName 初始恒为 default）。 */
const LEGACY_REDIRECTS: Array<[oldPath: string, newUrl: string]> = [
  ["/ontology/glossaries", "/ontology/governance/glossary"],
  ["/ontology/classifications", "/ontology/governance/categories"],
  ["/ontology/metrics", "/ontology/governance/metrics"],
  ["/ontology/domains", "/ontology/data-marketplace/domains"],
  // 服务列表迁连接库（批 A2 函数 redirect；页内状态参数化已由 tab 迁 node——
  // 默认展开 databases 树节点，落点 URL 以现行实现为准）
  ["/ontology/services", "/ontology/connections?type=databases&node=type::databases"],
  // 配置中心退役 → 自定义属性-数据表（批 A2）
  ["/ontology/settings", "/ontology/custom-properties/table"],
  // 工作区平铺路径迁应用详情侧栏（批 A2），graph/governance/ontology 命中链式 redirect
  ["/ontology/graph", "/ontology/console/applications/default/modeling"],
  ["/ontology/governance/ontology", "/ontology/console/applications/default/modeling"],
  ["/ontology/console/modeling", "/ontology/console/applications/default/modeling"],
  ["/ontology/console/library", "/ontology/console/applications/default/dashboard"],
  ["/ontology/rule-inference", "/ontology/console/applications/default/rules"],
  ["/ontology/quality", "/ontology/observability/data-quality"],
  ["/ontology/insights", "/ontology/data-insights/data-assets"],
  // T5：摄取管线旧路径转采集任务聚合页
  ["/ontology/pipelines", "/ontology/ingestion-tasks"],
  ["/ontology/tables/__e2e_legacy__", "/ontology/entities/table/__e2e_legacy__"],
];

/**
 * 甄别控制台错误：剔除已知环境噪声后仍为真才拦截（页面渲染正确性由各页锚点断言兜底）。
 * 噪声清单：
 * - warning/[HMR]/Vue Devtools：沿用既有口径
 * - 资源级 404：洞察图表/kpi/events-subscriptions 等端点当前后端构建未挂载（页面渲染空态）
 * - 资源级 500：全量遍历压力下共享 Redis 连接池瞬时耗尽（单独探测均 200）
 * - [useDataTable] 取数失败日志：events/subscriptions 未挂载的回声
 *   （列分页 .length undefined 崩溃已由 ba2b88bd 修复，不再白名单）
 */
const isCriticalError = (err: string) =>
  !err.includes("warning") &&
  !err.includes("Warning") &&
  !err.includes("[HMR]") &&
  !err.includes("Download the Vue Devtools") &&
  !/Failed to load resource: the server responded with a status of (404|500)/.test(err) &&
  !/^\[useDataTable\] 远程数据加载失败/.test(err);

/**
 * 侧栏点击走查序列（按侧栏树序：先资源中心组内「本体库」，再「元数据」组 16 叶）。
 * group=组标签文本（纯文本 GroupLabel，全条目必带）；subgroup=组内折叠分组名
 * （缺省=组内二级直达 menu-button，带值=先展开折叠组再点三级 menu-sub-button）；
 * leaf=菜单叶名；path=预期最终路由（与 ONTOLOGY_PAGES 同 path 值）。
 */
const MENU_WALK: Array<{ group: string; subgroup?: string; leaf: string; path: string }> = [
  // 本体中心组直达叶（侧栏 IA 改版：原「元数据」组并入本体中心；本体应用入口
  // 亦迁入本体中心组——资源中心组现无「本体库」叶，applications 页由下方直达叶覆盖）
  { group: "本体中心", leaf: "概览", path: "/ontology/my-data" },
  { group: "本体中心", leaf: "探索", path: "/ontology/explore" },
  { group: "本体中心", leaf: "血缘关系", path: "/ontology/lineage" },
  { group: "本体中心", leaf: "洞察", path: "/ontology/data-insights" },
  // 三级折叠分组：本体中心 → 数据市场/数据治理/数据观测（menus 接口实证结构）
  { group: "本体中心", subgroup: "数据市场", leaf: "域", path: "/ontology/data-marketplace/domains" },
  {
    group: "本体中心",
    subgroup: "本体应用",
    leaf: "数据产品",
    path: "/ontology/data-marketplace/data-product",
  },
  {
    group: "本体中心",
    subgroup: "本体应用",
    leaf: "分类与标签",
    path: "/ontology/governance/categories",
  },
  {
    group: "本体中心",
    subgroup: "本体应用",
    leaf: "术语库",
    path: "/ontology/governance/glossary",
  },
  {
    group: "本体中心",
    subgroup: "本体应用",
    leaf: "指标与目标",
    path: "/ontology/governance/metrics",
  },
  { group: "本体中心", subgroup: "数据治理", leaf: "任务", path: "/ontology/tasks" },
  {
    group: "本体中心",
    subgroup: "本体应用",
    leaf: "数据质控",
    path: "/ontology/observability/data-quality",
  },
  {
    group: "本体中心",
    subgroup: "本体应用",
    leaf: "事件管理",
    path: "/ontology/observability/incident-manager",
  },
  {
    group: "本体中心",
    subgroup: "本体应用",
    leaf: "提醒",
    path: "/ontology/observability/alerts",
  },
  {
    group: "本体中心",
    subgroup: "本体应用",
    leaf: "测试库",
    path: "/ontology/observability/test-library",
  },
];

const ANCHOR_BY_PATH = new Map(ONTOLOGY_PAGES.map((p) => [p.path, p.anchor]));

function anchorLocator(page: Page, anchor: PageAnchor): Locator {
  if (anchor.heading) {
    return page.getByRole("heading", {
      name: anchor.heading,
      exact: true,
      ...(anchor.level ? { level: anchor.level } : {}),
    });
  }
  if (anchor.headingContains) {
    return page.getByRole("heading", { name: anchor.headingContains });
  }
  if (anchor.aside) {
    return page.getByRole("complementary", { name: anchor.aside });
  }
  return page.getByPlaceholder(anchor.placeholder!, { exact: true });
}

// ============================================================================
// 测试用例
// ============================================================================

test.describe("Ontology 模块冒烟测试", () => {
  test.beforeEach(async ({ page, request }) => {
    await iamUserLogin(page, request);
  });

  // ===========================================================================
  // 1. 菜单遍历测试
  // ===========================================================================

  test("遍历所有 Ontology 菜单页面路径", async ({ page }) => {
    test.setTimeout(300_000);
    for (const { path, anchor } of ONTOLOGY_PAGES) {
      const response = await page.goto(path);
      expect(response?.status()).toBe(200);

      // 页面存在常驻连接（站内信 SSE / 洞察轮询），禁用 networkidle 等待；
      // 懒加载 chunk 就绪前 body 可能为空，改为等待各页首个关键锚点。
      // 冷启动 vite 首访重 chunk（洞察图表等）编译可超 15s，放宽到 30s
      expect(page.url()).toContain(path);
      await expect(anchorLocator(page, anchor)).toBeVisible({ timeout: 30000 });
    }
  });

  // ===========================================================================
  // 2. 页面基础渲染验证
  // ===========================================================================

  for (const { path, anchor } of ONTOLOGY_PAGES) {
    test(`页面基础渲染: ${path}`, async ({ page }) => {
      await page.goto(path);
      await waitForSkeletonGone(page, 10000);

      await expect(anchorLocator(page, anchor)).toBeVisible({ timeout: 30000 });

      await verifyPageHasContent(page);
    });
  }

  // ===========================================================================
  // 3. 旧路径 redirect 兼容（存量书签零 404）
  // ===========================================================================

  test("旧路径全部 redirect 落位新 IA", async ({ page }) => {
    test.setTimeout(180_000);
    // redirect 依赖动态路由注册（守卫等 ready 后重导航，实测 ~2s；重负载下更慢），
    // 先访问任一 ontology 页等菜单组渲染（=menus 下发+addRoute 完成），再逐条断言
    await page.goto("/ontology/my-data");
    await expect(page.getByText("本体中心", { exact: true }).first()).toBeVisible({ timeout: 20000 });
    for (const [oldPath, newUrl] of LEGACY_REDIRECTS) {
      await page.goto(oldPath);
      await expect(page).toHaveURL(newUrl, { timeout: 15000 });
    }
  });

  // ===========================================================================
  // 4. 探索页搜索交互
  // ===========================================================================

  test("探索页搜索交互", async ({ page }) => {
    await page.goto("/ontology/explore");
    await waitForSkeletonGone(page, 10000);

    // 资产列表工具栏搜索框（Alon 版为即时过滤，无独立搜索按钮）
    const searchInput = page.getByPlaceholder("搜索名称、描述", { exact: true });
    await expect(searchInput).toBeVisible({ timeout: 15000 });

    // 空库/有库均不应报错：输入关键词触发过滤
    await searchInput.fill("demo");

    // 结果表格仍在（空结果亦渲染表头）
    await expect(page.locator("table").first()).toBeVisible({ timeout: 15000 });
  });

  // ===========================================================================
  // 5. 无控制台错误
  // ===========================================================================

  test("全页面遍历无控制台错误", async ({ page }) => {
    test.setTimeout(300_000);
    const errors = captureConsoleErrors(page);

    for (const { path } of ONTOLOGY_PAGES) {
      await page.goto(path);
      // 页面存在常驻连接（站内信 SSE），禁用 networkidle，固定等待渲染稳定
      await waitForSkeletonGone(page, 10000);
      await page.waitForTimeout(1000);
    }

    const criticalErrors = errors.filter(isCriticalError);
    expect(criticalErrors).toHaveLength(0);
  });

  // ===========================================================================
  // 6. 侧栏菜单点击全走查（真实浏览器菜单导航）
  // ===========================================================================

  test("侧栏菜单点击全走查（本体中心直达叶 + 本体应用三级）", async ({ page }) => {
    test.setTimeout(480_000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/ontology/my-data");
    await waitForSkeletonGone(page, 10000);
    // 侧栏菜单随 /iam/console/v1/users/menus 异步下发；组标签渲染为纯文本 GroupLabel，
    // 等资源中心与本体中心两个组标签出现（后者为模块标签三级形态的一级组，原「元数据」组已并入）
    await expect(page.getByText("资源中心", { exact: true })).toBeVisible({
      timeout: 15000,
    });
    await expect(
      page
        .locator('[data-sidebar="group"]')
        .filter({ has: page.getByText("本体中心", { exact: true }) })
        .first()
    ).toBeVisible({ timeout: 15000 });

    const fullText = (text: string) =>
      new RegExp(`^\\s*${text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*$`);

    for (const { group, subgroup, leaf, path } of MENU_WALK) {
      // 作用域=组标签所在 SidebarGroup（data-sidebar="group"）隔离跨组同名项；
      // 组内直达叶为二级 menu-button，折叠分组子叶为三级 menu-sub-button
      //（先确保所在折叠组展开——点击组触发按钮，路由命中子树时组会自动保持展开）
      const groupScope = page
        .locator('[data-sidebar="group"]')
        .filter({ has: page.getByText(group, { exact: true }) });
      const clickCurrent = async () => {
        if (!subgroup) {
          await groupScope
            .locator('[data-sidebar="menu-button"]')
            .filter({ hasText: fullText(leaf) })
            .first()
            .click();
        } else {
          const subButton = groupScope
            .locator('[data-sidebar="menu-sub-button"]')
            .filter({ hasText: fullText(leaf) })
            .first();
          if (!(await subButton.isVisible())) {
            await groupScope
              .locator('[data-sidebar="menu-button"]')
              .filter({ hasText: fullText(subgroup) })
              .first()
              .click();
          }
          await subButton.click();
        }
      };
      // 洞察叶落 index 页 onMounted replace 的 data-assets 子路由；
      // 设置页会自写 ?category=service 类目 query——统一断言路径精确 + 可选 query
      const expectedUrl =
        path === "/ontology/data-insights" ? "/ontology/data-insights/data-assets" : path;
      const expectedRe = new RegExp(`${expectedUrl.replace(/([/?])/g, "\\$1")}(\\?.*)?$`);
      // 懒组件 import 在 vite dev 按需编译下可能 pending 数秒（并发 worker 打满
      // 转换管道时尤甚，如血缘图谱页），导航 URL 会停留上一叶直至落地——断言给足
      // 首编窗口；页面 onMounted 异步 query 回写覆盖 push 时（如 glossary 选中项
      // ?glossary= 回写）重放一次点击
      for (let attempt = 1; attempt <= 2; attempt++) {
        await clickCurrent();
        try {
          await expect(page).toHaveURL(expectedRe, { timeout: 15000 });
          break;
        } catch (error) {
          if (attempt === 2) throw error;
        }
      }
      const anchor = ANCHOR_BY_PATH.get(path);
      if (anchor) {
        await expect(anchorLocator(page, anchor)).toBeVisible({ timeout: 30000 });
      }
    }
  });
});
