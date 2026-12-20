# AGE 全量重建（resync）补验 Runbook

> **状态：⏸️ 阻塞中** —— 开发库 `age 1.7.0` 扩展已装但 `graphid_ops` schema 缺失
> （2026-09-27 探针证据见下），`create_graph` 失败，AGE 正路径不可用；SQL 回退路径
> 生产可用，业务不受阻。本 runbook 供 **DBA 修复扩展后** 按步补验，不模拟、不绕过。

## 1. 背景

| 事项 | 说明 |
|------|------|
| AGE 用途 | 元数据级知识图谱投影（图名 `ontology_{tenant_id}`）：节点 = 注册表实体，边 = `entity_relation` 白名单投影（termRelation→RELATED_TO / tagOf→TAGGED / assetOf→ASSET_OF / lineage→LINEAGE） |
| 代码入口 | `ontology/services/age_graph_service.py`（ensure_graph/drop_graph/resync）+ `graph_query_service.py`（AGE 优先、SQL 边表递归回退）+ `controllers/graph_admin_controller.py`（resync 端点，redis 锁互斥） |
| 阻塞点 | AGE catalog 函数链依赖 `graphid_ops` schema；该 schema 缺失时 `create_graph` 直接失败，投影/重建/AGE 查询全部降级 SQL 回退 |
| 立项探测证据（2026-09-27） | ① `pg_extension` 存在 `age 1.7.0`；② `SELECT graphid_ops._subscribe()` 报 `InvalidSchemaNameError`（schema 缺失）；③ `SELECT ag_catalog.create_graph('...')` 失败 |

## 2. 前置探针（DBA 修复后先跑这一步）

psql 连开发库，三步顺序执行：

```sql
-- ① 扩展版本（期望 age >= 1.7.0）
SELECT extname, extversion FROM pg_extension WHERE extname = 'age';

-- ② graphid_ops 存在性（期望返回 1 行；修复前返回 0 行）
SELECT nspname FROM pg_namespace WHERE nspname = 'graphid_ops';

-- ③ create_graph 冒烟（临时图，用后即删；期望不报错）
SELECT ag_catalog.create_graph('ontology_probe_smoke');
SELECT ag_catalog.drop_graph('ontology_probe_smoke', true);
```

**判定**：三步全过才进入第 3 节；②返回 0 行或③报错 → 退回 DBA 继续修复。

## 3. 修复后重放步骤

1. **resync 全量重建**：`POST /ontology/console/v1/graph/resync`（Bearer 认证 + 租户
   上下文）。并发触发被 redis 锁拒绝（409「图谱重建进行中」）；重建期间图查询持续
   可用（自动回退 SQL）。响应 `{"graph": "ontology_<tenant>", "nodes": N}`，其中
   N = SQL 侧存活实体总数（注册表逐实体族遍历累加）。
2. **节点计数对照**：AGE 侧计数须等于 resync 响应的 `nodes`：

   ```sql
   SELECT * FROM ag_catalog.cypher('ontology_<tenant>', $$ MATCH (n) RETURN count(n) $$) AS (v agtype);
   ```

3. **边计数对照**（SQL 侧基准 vs AGE 侧投影）：

   ```sql
   -- SQL 侧：白名单关系总数
   SELECT count(*) FROM ontology.entity_relation
   WHERE relation IN ('termRelation', 'tagOf', 'assetOf', 'lineage');

   -- AGE 侧：投影边总数
   SELECT * FROM ag_catalog.cypher('ontology_<tenant>', $$ MATCH ()-[r]->() RETURN count(r) $$) AS (v agtype);
   ```

   **口径**：允许 AGE ≤ SQL——已删除端点实体的边在投影中被摘除（resync 只投影
   存活实体及其关联边）；偏差显著（>5%）时按 FQN 抽样定位缺失边。
4. **抽样 FQN 一致性**：从任一实体族表抽 5 个存活 FQN，逐一在 AGE 命中：

   ```sql
   -- SQL 侧抽样（以表资产族为例，其余实体族同法）
   SELECT fully_qualified_name FROM ontology.<entity_table> WHERE deleted = false LIMIT 5;

   -- AGE 侧命中（逐个 FQN 执行）
   SELECT * FROM ag_catalog.cypher('ontology_<tenant>', $$ MATCH (n {fqn: '<FQN>'}) RETURN n.name $$) AS (v agtype);
   ```

5. **图查询回退路径回归**：调用
   `GET /ontology/console/v1/graph/neighbors/{entity_id}`、
   `GET /ontology/console/v1/graph/paths?from=&to=`、
   `GET /ontology/console/v1/graph/subgraph/{entity_id}?depth=2`，
   确认响应 `dataSource` 由回退态 `sql` 恢复为 `age`，且结果与 SQL 回退一致。

## 4. AGE 三坑（代码已规避，手工排查同样适用）

| 坑 | 规避 |
|----|------|
| Cypher 函数须 `ag_catalog.cypher` 全限定 | 所有投影/查询 SQL 已全限定（`age_graph_service` / `graph_query_service`） |
| 递归 CTE 种子参数须 `CAST(... AS varchar)` | SQL 回退路径种子查询已 CAST |
| 失败语句污染事务 | 任何 AGE 语句失败后先 rollback 再走回退（`graph_query_service` 回退分支） |

## 5. 收尾

- 总控文档 `docs/openmetadata/integration/本体集成开发文档.md` 矩阵 #11 由 ⏸️ 改 ✅ 并注补验日期。
- 实施记录 `docs/openmetadata/integration/ontology模块实施记录.md` 遗留 1 状态同步更新。
