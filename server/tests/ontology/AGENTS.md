# AGENTS.md

本文件为 ontology 子仓后端测试指南。

## 目录结构

```text
server/tests/ontology/
├── conftest.py        # 布局自适应 + 镜像 fixtures + 写路径副作用隔离
├── unit/              # 单元测试（controllers/services/models/module/graph/listeners/tasks）
├── integration/       # 集成测试（真库；conftest 自带 postgres_engine，不可用自动 skip）
└── e2e/               # 后端 e2e（e2e_backend_server.py 自举服务）
```

## conftest 自适应

`conftest.py` 不依赖主仓 conftest，两种布局自适应：
- **主仓工作区**（挂载点 `server/python/src/modules/ontology`）：向上探测 `framework` 兄弟层定位主仓 `src` 入 `sys.path`，`APP_CONFIG_DIR` 指向 `server/config`
- **子仓独立检出**：按 `server/src` 约定定位入 `sys.path`，`APP_CONFIG_DIR` 由测试床（bootstrap/）注入

镜像 fixtures：`integration_settings` / `postgres_available` / `postgres_engine`；autouse：`_reset_app_user_context`（ctx 复位）+ `_isolate_engine_side_effects`（事件发布/嵌入/图谱投递桩，进程级登记镜像 module.py）。

## 运行

```bash
# 主仓工作区（挂载点路径，主仓 venv）
python -m pytest server/python/src/modules/ontology/server/tests/ontology -q

# 子仓独立检出
python -m pytest server/tests/ontology -q

# 仅 unit（不触库）
python -m pytest server/tests/ontology/unit -q
```

## 测试规则

- 异步用例 `@pytest.mark.asyncio`（主仓 pyproject `asyncio_mode=auto`；独立检出须 `pytest.ini` 或 `--asyncio-mode=auto` 自带）
- integration 触发真实 PostgreSQL（schema `ontology`），服务不可用自动 skip；用例自带数据清理
- 单测聚焦领域逻辑：写路径外部副作用（事件发布/嵌入/图谱投递）已被 conftest 统一桩掉，验证发布/投递行为的用例在用例内自行覆盖桩
- 新增依赖进主仓 `pyproject.toml` 依赖组 `ontology`
