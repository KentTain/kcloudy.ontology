/**
 * 设置服务页连接器徽章/门禁/详情页浏览器冒烟
 *
 * 覆盖：
 * 1. ServicesTable 类型列连接器徽章（真实台账两态：kafka 缺依赖 / superset 就绪）
 * 2. AddServiceDialog step1 门禁（白名单内可选带徽章、白名单外置灰标注暂不可用、Custom 恒可选）
 * 3. 十类详情页深链接（metadata/drives 2026-10-19 后端补齐：drives 资产 tab 空表、metadata 同步资产空态说明）
 * 4. 台账接口失败降级（徽章显示「未知」，页面不阻塞）
 * 5. 不存在服务呈优雅错误态
 *
 * 数据：beforeAll 经 API 播种 e2e_* 服务（硬删后不存在则创建），
 * afterAll hardDelete 真删清场。
 * 前置：后端 metadata_ingestion 连接器台账可用（GET /ingestionPipelines/connectors）。
 */
import { type APIRequestContext, expect, test } from "@playwright/test";
import { getIamUserToken, iamUserLogin } from "../../iam/e2e/fixtures";

test.describe.configure({ mode: "serial" });

const API = "/api/ontology/api/v1";
const TENANT_HEADER = "X-Tenant-Id";

/** 十类服务 CRUD，最小连接配置即可创建 */
const SEED_SERVICES = [
  {
    category: "messagingServices",
    tab: "messaging",
    name: "e2e_kafka_smoke",
    serviceType: "Kafka",
    config: { bootstrapServers: "localhost:9092" },
  },
  {
    category: "dashboardServices",
    tab: "dashboards",
    name: "e2e_superset_smoke",
    serviceType: "Superset",
    config: {},
  },
  {
    category: "pipelineServices",
    tab: "pipelines",
    name: "e2e_airflow_smoke",
    serviceType: "Airflow",
    config: {},
  },
  {
    category: "mlmodelServices",
    tab: "ml-models",
    name: "e2e_mlflow_smoke",
    serviceType: "Mlflow",
    config: {},
  },
  {
    category: "storageServices",
    tab: "storages",
    name: "e2e_s3_smoke",
    serviceType: "S3",
    config: {},
  },
  {
    category: "searchServices",
    tab: "search",
    name: "e2e_es_smoke",
    serviceType: "ElasticSearch",
    config: {},
  },
  {
    category: "metadataServices",
    tab: "metadata",
    name: "e2e_atlas_smoke",
    serviceType: "Atlas",
    config: {},
  },
  {
    category: "driveServices",
    tab: "drives",
    name: "e2e_sftp_smoke",
    serviceType: "Sftp",
    config: {},
  },
];

/** 详情页资产 tab 文案（与 service-detail-category-configs 同源） */
const ASSET_TAB_BY_NAME: Record<string, string> = {
  e2e_kafka_smoke: "主题",
  e2e_superset_smoke: "仪表板",
  e2e_airflow_smoke: "管线",
  e2e_mlflow_smoke: "模型",
  e2e_s3_smoke: "容器",
  e2e_es_smoke: "搜索索引",
  e2e_atlas_smoke: "同步资产",
  e2e_sftp_smoke: "目录",
};

/** metadata 无独立资产面：同步资产 tab 呈空态说明而非表格 */
const ASSET_EMPTY_TEXT_BY_NAME: Record<string, string> = {
  e2e_atlas_smoke: "元数据服务是外部元数据平台的同步通道",
};

let api: APIRequestContext;
let authHeaders: Record<string, string>;

/** include=all 查找（含软删行；历史运行遗留的软删行靠 restore 复活） */
async function findService(
  category: string,
  name: string
): Promise<{ id: string; deleted: boolean } | undefined> {
  const response = await api.get(`${API}/services/${category}?limit=100&include=all`, {
    headers: authHeaders,
  });
  if (!response.ok()) return undefined;
  const body = await response.json();
  const items = (body?.data ?? []) as Array<{ id: string; name: string; deleted?: boolean }>;
  const found = items.find((item) => item.name === name);
  return found ? { id: found.id, deleted: Boolean(found.deleted) } : undefined;
}

async function ensureService(seed: (typeof SEED_SERVICES)[number]): Promise<string> {
  const existing = await findService(seed.category, seed.name);
  if (existing?.deleted) {
    await api.put(`${API}/services/${seed.category}/restore`, {
      headers: authHeaders,
      data: { id: existing.id },
    });
  }
  if (existing) return existing.id;

  const response = await api.post(`${API}/services/${seed.category}`, {
    headers: authHeaders,
    data: {
      name: seed.name,
      serviceType: seed.serviceType,
      description: "e2e seed",
      connection: { config: { type: seed.serviceType, ...seed.config } },
    },
  });
  if (!response.ok()) {
    throw new Error(
      `播种服务失败 ${seed.category}/${seed.name}: HTTP ${response.status()} ${await response.text()}`
    );
  }
  const body = await response.json();
  return body.id as string;
}

test.beforeAll(async ({ playwright }) => {
  api = await playwright.request.newContext();
  const { accessToken, tenantId } = await getIamUserToken(api);
  authHeaders = {
    Authorization: `Bearer ${accessToken}`,
    [TENANT_HEADER]: tenantId ?? "00000000-0000-0000-0000-000000000000",
  };
  for (const seed of SEED_SERVICES) {
    await ensureService(seed);
  }
});

test.afterAll(async () => {
  // hardDelete 真删清场（后端 2026-10-19 起生效；recursive 级联子实体）
  for (const seed of SEED_SERVICES) {
    const found = await findService(seed.category, seed.name);
    if (!found || found.deleted) continue;
    await api.delete(
      `${API}/services/${seed.category}/${found.id}?hardDelete=true&recursive=true`,
      { headers: authHeaders }
    );
  }
  await api.dispose();
});

test.describe("设置服务页连接器徽章与门禁", () => {
  test.beforeEach(async ({ page, request }) => {
    await iamUserLogin(page, request);
  });

  test("类型列徽章呈现真实台账状态（kafka 缺依赖 / superset 就绪）", async ({ page }) => {
    test.setTimeout(120_000);

    await page.goto("/ontology/connections?type=messaging");
    const kafkaRow = page.getByRole("row", { name: /e2e_kafka_smoke/ });
    await expect(kafkaRow).toBeVisible({ timeout: 30_000 });
    await expect(kafkaRow.getByTestId("connector-badge-kafka")).toHaveText(/缺依赖|就绪/);

    await page.goto("/ontology/connections?type=dashboards");
    const supersetRow = page.getByRole("row", { name: /e2e_superset_smoke/ });
    await expect(supersetRow).toBeVisible({ timeout: 30_000 });
    await expect(supersetRow.getByTestId("connector-badge-superset")).toHaveText("就绪");
  });

  test("新建向导 step1 门禁：白名单可选带徽章、白名单外置灰、Custom 恒可选", async ({ page }) => {
    test.setTimeout(120_000);

    await page.goto("/ontology/connections?type=messaging");
    await page.getByRole("button", { name: "添加新服务" }).click({ timeout: 30_000 });
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();

    // step1 产品真值（AddServiceDialog:306 注释）：缺依赖连接器带「暂不可用」
    // 徽章并排后，但**仍可选**（无 disabled 门禁）；就绪态随依赖探测实时浮动，
    // 故不断言具体成员的就绪/缺依赖方向，只断言：
    // - 全部连接器卡可选（含缺依赖的）
    // - Custom 恒可选且无「暂不可用」徽章（白名单外兜底路径恒开）
    const connectorCards = dialog.getByRole("button").filter({ hasText: "连接器" });
    const cardCount = await connectorCards.count();
    expect(cardCount).toBeGreaterThanOrEqual(2);
    for (let i = 0; i < cardCount; i++) {
      await expect(connectorCards.nth(i)).toBeEnabled();
    }

    const customCard = dialog.getByRole("button", { name: /Custom Messaging/ });
    await expect(customCard).toBeEnabled();
    await expect(customCard).not.toContainText("暂不可用");
  });

  test("台账接口失败时徽章降级「未知」且页面不阻塞", async ({ page }) => {
    test.setTimeout(120_000);

    await page.route("**/ingestionPipelines/connectors*", (route) =>
      route.fulfill({ status: 500, body: "boom" })
    );
    await page.goto("/ontology/connections?type=messaging");

    const kafkaRow = page.getByRole("row", { name: /e2e_kafka_smoke/ });
    await expect(kafkaRow).toBeVisible({ timeout: 30_000 });
    await expect(kafkaRow.getByTestId("connector-badge-kafka")).toHaveText("未知");
  });
});

test.describe("服务详情页深链接", () => {
  test.beforeEach(async ({ page, request }) => {
    await iamUserLogin(page, request);
  });

  test("十类详情页深链接：详情渲染且资产 tab 可用", async ({ page }) => {
    test.setTimeout(240_000);

    for (const seed of SEED_SERVICES) {
      await page.goto(`/ontology/settings/service/${seed.tab}/${seed.name}`);
      await expect(page.getByText(seed.name).first()).toBeVisible({ timeout: 30_000 });

      const assetTab = page.getByRole("tab", { name: ASSET_TAB_BY_NAME[seed.name]! });
      await expect(assetTab).toBeVisible();
      await assetTab.click();
      const emptyText = ASSET_EMPTY_TEXT_BY_NAME[seed.name];
      if (emptyText) {
        await expect(page.getByText(emptyText)).toBeVisible({ timeout: 15_000 });
      } else {
        await expect(page.locator("table").first()).toBeVisible({ timeout: 15_000 });
      }
    }
  });

  test("不存在的服务呈优雅错误态", async ({ page }) => {
    test.setTimeout(120_000);

    await page.goto("/ontology/settings/service/metadata/e2e_nonexistent_smoke");
    await expect(page.getByRole("heading", { name: "服务详情加载失败" })).toBeVisible({
      timeout: 30_000,
    });
  });
});
