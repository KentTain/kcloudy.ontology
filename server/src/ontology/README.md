# Ontology 本体与元数据中心模块

双中心治理平台模块：**本体中心**（本体应用、本体库、可视化建模、SKOS 概念、映射与推荐、实例工厂、能力问题 CQ、规则与推理、异步任务中心、质量与合规、版本发布与共享库、语义服务）与**元数据中心**（概览、探索、血缘、采集任务、观测、数据市场、数据治理、自定义属性；服务连接入口已迁资源中心「连接库」），外加数据质量、告警订阅、洞察 KPI、摄取管线、任务协作与规则推理能力。

## 模块来源与上游参考

```mermaid
graph LR
    UP["OpenMetadata 官方<br/>1.31.0"] --> ALON["alon 项目<br/>D:/Project/ai/Alon<br/>（已改造的 OM 1.31.0）"]
    UP2["OpenMetadata 上游<br/>D:/Project/ai/OpenMetadata"] --> ALON
    ALON -->|"双中心改造<br/>（元数据中心 + 本体中心）"| MOD["ontology 模块<br/>（本项目）"]
    OM207["OpenMetadata 2.0.7<br/>D:/Project/ai/marketplace/openmetadata"] -->|"整体升级对齐"| MOD
```

- 本模块按 **alon 项目**（`D:\Project\ai\Alon`，已改造的 OpenMetadata-1.31.0，原仓库 `D:\Project\ai\OpenMetadata`）的**双中心架构（元数据中心 + 本体中心）**进行改造
- 并整体升级对齐到对应的 **OpenMetadata 2.0.7**（上游参考 `D:\Project\ai\marketplace\openmetadata`）：RDF 资源面五组端点（实体序列化/SPARQL 只读与写/推理血缘/术语诊断/图探测）、ODCS 3.1.0 契约导入导出、filter 语义对齐等均来自 2.0.7 缺口补齐
- REST 契约对齐 OM 2.0.7 `/api/v1/{entity}`（camelCase、无 code/data 包装），认证走 iam Bearer JWT，ometa Python client `hostPort=http://<host>/ontology/api` 零补丁直连
- 配套摄取模块 `server/python/src/metadata_ingestion/`（98 连接器）、前端 `web/vue/src/ontology/`

## 双中心 IA（信息架构）

菜单双中心共 28 叶（`module.py get_module_definition()` 启动幂等下发；2026-11-02 配置中心退役，服务入口迁资源中心「连接库」、自定义属性升直达叶；2026-11-03 采集任务直达叶退役，`/ontology/ingestion-tasks` 路由保留）：

```mermaid
graph TD
    ONT["ontology"]
    ONT --> CONSOLE["本体中心"]
    ONT --> MC["元数据中心"]

    CONSOLE --> CG1["概览"]
    CONSOLE --> CG2["建模与数据"]
    CONSOLE --> CG3["推理与治理"]

    CG1 --> A1["本体应用 applications"]
    CG1 --> A2["本体库 library"]
    CG2 --> A3["可视化建模 modeling"]
    CG2 --> A4["SKOS 概念 concepts"]
    CG2 --> A5["映射与推荐 mappings"]
    CG2 --> A6["实例工厂 individuals"]
    CG3 --> A7["规则与推理 rules"]
    CG3 --> A8["质量与合规 quality"]
    CG3 --> A9["异步任务中心 jobs"]
    CG3 --> A10["能力问题 CQ competency-questions"]
    CG3 --> A11["版本发布与共享库 releases"]
    CG3 --> A12["语义服务 semantic"]

    MC --> M1["概览 mydata"]
    MC --> M2["探索 explore"]
    MC --> M3["血缘 lineage"]
    MC --> M5["数据洞察 data-insights"]
    MC --> M6["数据市场 data-marketplace"]
    MC --> M7["数据治理 governance"]
    MC --> M8["观测 observability"]
    MC --> M9["自定义属性 custom-properties"]

    M6 --> M6a["域 domains"]
    M6 --> M6b["数据产品 data-products"]
    M7 --> M7a["分类 classifications"]
    M7 --> M7b["术语表 glossaries"]
    M7 --> M7c["指标 metrics"]
    M7 --> M7d["任务 tasks"]
    M8 --> M8a["数据质控 quality"]
    M8 --> M8b["事件管理 incidents"]
    M8 --> M8c["提醒 alerts"]
    M8 --> M8d["测试库 test-library"]
```

## 项目结构

```
src/ontology/
├── module.py                    # 模块声明：路由装配顺序 / 双中心 IA 28 叶菜单 + 101 权限码 + 3 默认角色 / 任务 / 监听
├── registry.py                  # EntitySpec 能力矩阵（ALL/DEFAULT/SOCIAL/BULK/CSV）
├── entities/                    # EntitySpec 定义（按域分子模块，import 即幂等登记）
├── glossary_pack_registry.py    # 内置本体包常量（六包）+ 包校验/摘要
├── controllers/                 # 实体控制器工厂 + 各功能域 extra 控制器
│   └── workspace/               # 双中心工作区（application/artifact/competency/concept/individual/
│                                #   job/mapping/model/query/release/rule/shared_library/validation 14 控制器）
├── services/                    # 业务逻辑（与 controllers 同套功能域子目录 + integration/）
├── models/                      # 核心列 + payload JSONB + 版本表 + 共享边表
├── schemas/                     # OM camelCase 兼容契约（assets_v2/、workspace/ 子包）
├── common/                      # jsonb_utils / json_patch / exceptions 等公共工具
├── tasks/                       # 定时任务：每日快照 / KPI 评估 / profiler
├── listeners/                   # 事件匹配 → 告警投递队列
├── migrations/versions/         # alembic 单一 001 全量初始
├── scripts/                     # 运维脚本（pinyin 回填）
├── examples/                    # 可运行示例（HR 报告面：python -m ontology.examples.hr_report_demo）
└── docs/                        # 运维手册（AGE resync）

server/python/src/metadata_ingestion/   摄取模块（vendor OM ingestion 全树 + 连接器台账）
web/vue/src/ontology/                   前端（pages 按本体中心/元数据中心分域）
```

### 核心设计决策

| 决策 | 说明 |
|------|------|
| 双中心改造 | 按 alon 项目（`D:\Project\ai\Alon`）双中心架构重构菜单 IA 与 workspace 工作区：本体应用为容器，图/模型/实例/CQ/规则/发布等工作区资产内嵌应用段（`/ontology/applications/{name}/...`） |
| OM 2.0.7 对齐 | 实体级挂载 `/ontology/api/v1/{collection}`，camelCase 保真、无 code/data 包装；ometa client 零补丁直连；2.0.7 新面（RDF 资源面/ODCS 契约/filter 语义）逐组补齐 |
| 存储 | 核心列（id/name/fqn/version/deleted/tenant_id）+ payload JSONB + 版本表快照，schema `ontology` |
| 共享边表 | `entity_relation` 单表承载 termRelation/tagOf/assetOf/lineage/portOf/usageOf 等关系 |
| 实体引擎 | EntitySpec 注册表驱动 Controller 工厂（`create_handler`/`delete_handler`/`response_transformer` 钩子），模式端点自动生成 |
| 知识图谱 | AGE 只装元数据级节点/边，图名 `ontology_{tenant_id}`；工作区图按应用派生（`graph_naming` 六函数，应用上下文 ContextVar）；AGE 正路径受阻时 SQL 回退路径生产可用 |
| 检索 | `search_service` 双通道（pgvector 向量 + jieba 全文）rrf 融合，向量失败自动降级纯全文 |

## 功能说明

### 实体注册表（42 类型）

| 族 | 实体类型 |
|----|----------|
| 治理（7） | glossary、glossaryTerm、classification、tag、metric、domain、dataProduct |
| 数据源服务（11） | databaseService、dashboardService、apiService、messagingService、pipelineService、storageService、mlmodelService、searchService + **metadataService、driveService、dataObservabilityService**（OM 2.0.7 新增，driveService 支撑资源中心 Drive 族资产） |
| 资产 v1（6） | database、databaseSchema、table、dashboard、apiCollection、apiEndpoint |
| 资产 v2（9） | topic、pipeline、mlmodel、container、storedProcedure、query、dashboardDataModel、searchIndex、chart |
| 质量（3） | testSuite、testCase、testDefinition |
| 摄取（1） | ingestionPipeline |
| 子域（4） | eventSubscription、notificationTemplate、kpi、insightChart |
| 契约（1） | dataContract |

能力矩阵（`registry.py`）决定每个实体生成哪些模式端点：glossary = ALL（含 csv）；classification/tag = DEFAULT − social；query 仅 bulk；子域实体 = DEFAULT − bulk。

### 功能域

| 域 | 子目录 | 能力 |
|----|--------|------|
| 工作区 | workspace/ | 双中心工作区：本体应用（图标/配置/图名派生）+ 异步任务中心（推理/实例生成/SHACL 校验/发布，提交-轮询-取消-重试）+ 共享库/工件/版本发布 |
| 术语 | glossary/ | 术语表/术语 CRUD、层级、termRelation、CSV 导入导出、本体包（install/upload）、关系类型注册表 |
| 分类 | classification/ | classification/tag、打标（tagApplication）、反馈闭环、识别器读写 |
| 指标 | metric/ | metric CRUD、自定义计量单位 |
| 域 | domain/ | Domain/DataProduct、ports 管理（portOf 边 in/out 方向语义）、资产计数 |
| 数据服务 | service/ | 11 类服务 CRUD、连通测试、响应统一脱敏连接配置 |
| 资产 | asset/ | v1 六类 + v2 九类资产、FQN 层级链派生、样本数据/列画像/查询/joins 数据面 |
| 检索 | search/ | 双通道 rrf 检索、过滤叠加、分面、结构化 must/must_not、资产术语建议 |
| 血缘 | lineage/ | 血缘边写入（防环/深度截断）、平台/DQ 血缘、导出 ×3、OpenLineage 接入（单事件 + batch） |
| 图谱 | graph/ | AGE 投影/摘除/回退重建 + SQL 回退查询、图管理 console 面、RDF 资源面（OM 2.0.7 五组端点：实体序列化/SPARQL 只读与写/推理血缘/术语诊断/图探测） |
| 质量 | quality/ | 定义库 TestDefinition、testSuite/testCase、执行器（postgres 轻量 + vendor workflow）、结果/事件状态机/维度结果、OM alias filter 语义 |
| 告警 | alerts/ | EventSubscription、订阅匹配投递（重试/死信）、webhook 投递器、NotificationTemplate（Jinja2 沙箱） |
| 洞察 | insights/ | 每日快照、即席聚合、KPI 周期评估 |
| 摄取 | ingestion/ | ingestionPipeline CRUD + 运维面（deploy/trigger/kill/日志 SSE） |
| 协作 | collaboration/ | 任务审批流、会话 feed（线程/帖子/表情）、公告、任务表单、自定义属性 |
| 规则 | rule/ | 四条代码定义规则读时推理（子树展开/标签继承/术语闭包/血缘影响）、检索 under 操作符 |
| 契约 | contract/ | dataContract（宿主引用解析 + FQN 派生）+ ODCS 3.1.0 契约导入/导出（OM 2.0.7 对齐） |
| 实体引擎 | entity/ | 工厂/注册表仓储/序列化/数据面/CSV/social/owner/自定义属性/SSE 横切 |
| agent 工具面 | agent_tools/ | E2.1 专属 LLM 消费面（inner 只读 5 端点，供 ai 接口库导入 → 智能体工具调用） |

### 权限与角色

- `module.py get_module_definition()`：双中心 IA 28 叶三级分组（本体中心 3 分组 12 叶 + 元数据中心 5 直达叶/3 分组/自定义属性直达叶；服务连接入口迁资源中心连接库 document.connections）+ 101 权限码（`ontology:{resource}:{action}` 三段式）+ 3 默认角色，启动幂等下发
- 三档默认角色（OM 默认角色族语义梯度）：`ontologyViewer` 全资源只读 / `ontologySteward` 治理专员 = 只读 + 术语/分类/指标/血缘/质量/任务/契约编辑 + `asset:write` / `ontologyAdmin` 全量（含 SPARQL Update 写权限）；声明用通配符（`ontology:*:read` 等），同步链展开落库
- 实体权限资源与 EntitySpec `permission_resource` 对齐（注意 `pipeline` 被摄取管线占用，数据管线登记 `data-pipeline`）
- 租户开关：SystemSetting `ontology_features`（含 rule_inference_enabled、task_automation_enabled 等）

## 数据库迁移

alembic 单一 001（全量初始，历史链 002~004 已并入；修订号总长 ≤32 字符——`alembic_version` varchar(32) 约束）：68 表终态建表（实体引擎核心表、工作区双域表 om_ontology_application/om_ontology_job、映射修订历史 om_mapping_revision）；已归属 metadata_ingestion 的五张采集表（service_entity 两表 + ingestion_pipeline_entity 两表 + om_pipeline_run）不再建，004_drop_legacy_ingestion_tables 对偶清理随之退役。

## 操作示例

### 1. 双中心工作区：建本体应用 → 提交异步任务

本体中心各工作台资产均内嵌应用段（路径 `/ontology/applications/{name}/...`），先建应用再操作；默认应用 `default` 直通免建。`$TOKEN` 为 iam Bearer JWT，`$BASE=http://localhost:8080/ontology/api/v1`（默认端口 8080，见 `server/config/application.yml`）。

```bash
# 创建本体应用（name 规则：字母开头 3-64 位字母数字下划线）
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name": "hr", "displayName": "HR 本体应用", "description": "人力资源域建模"}' \
  $BASE/ontology/applications

# 查看应用详情与其工作区图名（按应用派生，无散落图常量）
curl -s -H "Authorization: Bearer $TOKEN" $BASE/ontology/applications/hr
curl -s -H "Authorization: Bearer $TOKEN" $BASE/ontology/applications/hr/graph

# 提交推理异步任务（同族还有 individual-generation / shacl-validation / release-publish）
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{}' $BASE/ontology/applications/hr/workspace/jobs/inference

# 轮询任务 / 取消 / 重试
curl -s -H "Authorization: Bearer $TOKEN" \
  $BASE/ontology/applications/hr/workspace/jobs/<job_id>
curl -s -X POST -H "Authorization: Bearer $TOKEN" \
  $BASE/ontology/applications/hr/workspace/jobs/<job_id>/cancel
```

应用不存在时所有内嵌段端点统一 404（router 级依赖校验）。

### 2. 浏览与安装内置本体包

```bash
curl -s -H "Authorization: Bearer $TOKEN" $BASE/ontologyPacks
```

```json
{
  "data": [
    {
      "name": "hr-open",
      "displayName": "HR-Open 人力资源入门包",
      "description": "HR Open Standards 劳动力概念入门子集：工作者/职位/组织/薪酬四族。…",
      "termCount": 9,
      "relationCount": 0
    },
    {"name": "fibo", "displayName": "FIBO 金融本体入门包", "termCount": 8, "relationCount": 0},
    {"name": "fhir", "displayName": "HL7 FHIR 医疗入门包", "termCount": 12, "relationCount": 0},
    {"name": "gs1", "displayName": "GS1 核心词表包", "termCount": 8, "relationCount": 0},
    {"name": "epcis", "displayName": "EPCIS 供应链事件包", "termCount": 10, "relationCount": 0},
    {"name": "isa-95", "displayName": "ISA-95 制造运营包", "termCount": 9, "relationCount": 0}
  ]
}
```

六个内置包均为 OM trunk 迁移的 starter 形态（仅层级边、无 typed 关系）；hr-open 为 HR 域劳动力概念（工作者/职位/组织/薪酬四族）。

### 3. 安装 hr-open

```bash
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{}' $BASE/ontologyPacks/hr-open/install
```

```json
{"glossary": "hr-open", "termsCreated": 9, "relationsCreated": 0}
```

- 单事务原子安装：建术语表 `hr-open` + 9 个术语（含层级/同义词），失败零写入
- 目标术语表同名（含软删）409 零写入；传 `{"targetGlossary": "hr-open-2026"}` 可装到新表
- 装出的术语层级（parent 链，FQN 由服务端逐级拼派）：

```
Worker                     Position
├── Employee               └── Job
└── Contractor
Organization               Compensation
└── Department             └── Benefit
```

### 4. 检索术语

```bash
# 按 FQN 精确取（层级链即 FQN 段）
curl -s -H "Authorization: Bearer $TOKEN" \
  $BASE/glossaryTerms/name/hr-open.Worker.Employee

# 取术语表本身
curl -s -H "Authorization: Bearer $TOKEN" $BASE/glossaries/name/hr-open
```

深层链同理可检索（如 isa-95 五级链 `isa-95.Enterprise.Site.Area.WorkCenter.WorkUnit`）。术语安装后状态为 `Draft`，经审批流转（见步骤 6）。

### 5. 建术语间 typed 关系

关系类型走注册表：系统内置 12 类（relatedTo/synonymOf/antonymOf/hypernymOf/hyponymOf/partOf/hasPart/calculatedFrom/usedToCalculate/seeAlso/subClassOf/superClassOf），可注册自定义类型。

```bash
# 查看注册表（新租户首次访问惰性物化系统种子）
curl -s -H "Authorization: Bearer $TOKEN" $BASE/glossaryTermRelationTypes

# 注册 HR 域自定义类型
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"code": "worksIn", "displayName": "任职于"}' $BASE/glossaryTermRelationTypes

# 建边：Job 任职于 Department（termId 为对端术语 id，从步骤 4 的响应取）
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"termId": "<department_term_id>", "relationType": "worksIn"}' \
  $BASE/glossaryTerms/<job_term_id>/relatedTerms
```

```json
{"fromId": "<job_term_id>", "toId": "<department_term_id>", "relationType": "worksIn"}
```

- 未注册类型建边 400；系统类型禁改删；删除在用类型 409（先解绑再删）
- 查询已建关系：`GET $BASE/glossaryTerms/{id}/relatedTerms`（双向汇总，携带 relationType）；`GET /glossaryTerms/relationTypes/usage` 看类型用量

### 6. 术语审批（GlossaryApproval 任务流）

术语发布走任务审批：对术语发起 GlossaryApproval 任务，审批人 resolve 后术语状态同事务流转。

```bash
# 发起审批（about 为 entityLink 形态 `<#E::{实体类型}::{fqn}>`）
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
    "type": "GlossaryApproval",
    "about": "<#E::glossaryTerm::hr-open.Position>",
    "assignees": [{"id": "user-001"}]
  }' $BASE/tasks

# 审批人处理（权限 = assignee ∪ creator ∪ ontology:task:write）
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"resolutionType": "Approved", "comment": "同意发布"}' \
  $BASE/tasks/<task_id>/resolve
```

- resolve(Approved|Rejected) 后 `hr-open.Position` 的 `status` 随 resolutionType 流转（Approved/Rejected），与 resolution 同事务
- 任务状态机 `Open → resolve(Approved|Rejected) | close(Completed|Cancelled)`，终态 409 不可逆
- 其他任务类型的副作用：DescriptionUpdate·Approved → PATCH description（版本递增）；TagUpdate·Approved → 写顶层 tags；RequestApproval/Generic 仅记录
- 配套自动化：`POST $BASE/taskAutomationRules` 可按事件（如术语创建）自动建 GlossaryApproval 任务（租户开关 `task_automation_enabled`，默认关）

### 7. 前端对应入口

- **本体中心** `/ontology/console/*`：`/ontology/console/applications`（本体应用）、`/ontology/console/library`（本体库，左树右结构，「本体包」入口 OntologyPackDialog 可浏览/安装内置包与上传自定义包）、`modeling`/`concepts`/`mappings`/`individuals`/`competency-questions`/`rules`/`jobs`/`quality`/`releases`/`semantic` 各工作台
- **元数据中心**：`/ontology/my-data`（概览）、`/ontology/explore`（探索）、`/ontology/lineage`（血缘）、观测（`alerts`/`incidents`/`quality`/`test-definitions`）、数据市场（`data-marketplace/domains`、`data-marketplace/data-product`）、数据治理（`governance/glossary`、`governance/categories`、`governance/metrics`、`tasks`）、`/ontology/custom-properties/table`（自定义属性直达叶）；`/ontology/ingestion-tasks`（采集任务）路由保留但菜单叶已退役
- **任务中心** `/ontology/tasks`：审批收件箱（认领/处理/评论）
- 上传自定义包：`POST $BASE/ontologyPacks/upload`（`{"pack": {...}, "dryRun": true}` 先全量预检返回行级错误，再 `dryRun: false` 原子导入）

### 8. agent 工具面（LLM 消费，E2.1）

inner 面无 JWT，鉴权=X-Tenant-Id 头（fail-closed）；全 GET 只读，设计为智能体工具（经 ai 接口库导入 OpenAPI → tool-bus 装配 → hermes 领域智能体调用）：

```bash
# 跨域检索元数据（实体/术语混合，rrf 排序）
curl -s -H "X-Tenant-Id: $TENANT_ID" \
  "$BASE/ontology/inner/v1/agent-tools/search-metadata?q=customer&limit=5"

# 实体详情 / 术语详情 / 血缘图 / 质量结果
curl -s -H "X-Tenant-Id: $TENANT_ID" \
  "$BASE/ontology/inner/v1/agent-tools/entity-detail?collection=tables&fqn=hr-open.db.hr.customer"
curl -s -H "X-Tenant-Id: $TENANT_ID" \
  "$BASE/ontology/inner/v1/agent-tools/term-detail?fqn=hr-open.glossary.客户"
curl -s -H "X-Tenant-Id: $TENANT_ID" \
  "$BASE/ontology/inner/v1/agent-tools/lineage?collection=tables&ref=hr-open.db.hr.customer&direction=both&depth=2"
curl -s -H "X-Tenant-Id: $TENANT_ID" \
  "$BASE/ontology/inner/v1/agent-tools/entity-quality?entity_type=table&fqn=hr-open.db.hr.customer"
```

统一 tag=agent-tools：接口库按该 tag 过滤导入即可纳管全部端点；read_only 端点走工具桥自动免审，无需凭证注册。

## 测试

```bash
uv run pytest tests/ontology/ -v                # 单元 + mock 集成（1200+ 用例）
uv run pytest tests/ontology/integration/ -v    # 真库集成（会落库，用后按租户 DELETE 清理）

cd web/vue && pnpm test:unit tests/ontology/ --run   # 前端 vitest
```

## 相关文档

- 功能设计文档库（双中心分册）：[docs/features/ontology/](../../../../../docs/features/ontology/)（本体中心 13 篇 + 元数据中心 6 篇 + HR 对接手册）
- OpenMetadata 迁移与差距矩阵：`docs/openmetadata/integration/本体集成开发文档.md`
- 本体包迁移与扩展示例：`docs/openmetadata/integration/本体包迁移与扩展示例说明.md`
- 模块实施记录：`docs/openmetadata/integration/ontology模块实施记录.md`
- 开发指南（接口契约/开发规则/常见坑）：[AGENTS.md](AGENTS.md)
