"""ontology 子仓独立测试 conftest（薄镜像主仓 server/python/tests/conftest.py 的 ontology 消费面）。

不依赖主仓 conftest，两种布局自适应：
- 主仓工作区（子仓挂载于 server/python/src/modules/ontology）：向上探测 framework
  兄弟层定位主仓 src 入 sys.path，APP_CONFIG_DIR 指向 server/config
- 子仓独立检出（server/web 体例）：按 server/src 约定定位入 sys.path，
  APP_CONFIG_DIR 由 testbed 注入

镜像 fixtures：integration_settings / postgres_available / postgres_engine
（ontology 集成测试消费）+ ctx 复位 autouse（防用户上下文跨用例泄漏）+
引擎写路径副作用隔离（事件发布 + 嵌入/图谱任务投递桩）。
"""

import logging
import os
import socket
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio

HERE = Path(__file__).resolve().parent  # server/tests/ontology


def _find_src_root():
    # 主仓工作区：向上探测 framework 兄弟层（src 下 ontology 与 framework 等模块同层）
    for cand in HERE.parents:
        if (cand / "framework" / "__init__.py").exists():
            return cand
    # 子仓独立检出：server/tests/ontology → server/src（含 ontology 包）
    for cand in HERE.parents:
        if (cand / "src" / "ontology" / "__init__.py").exists():
            return cand / "src"
    return None


SRC_ROOT = _find_src_root()
if SRC_ROOT and str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

os.environ.setdefault("PYTHON_SERVICE_ENV", "local")
os.environ.setdefault("TZ", "Asia/Shanghai")

if SRC_ROOT is not None and SRC_ROOT.name == "src":
    _main_config_dir = SRC_ROOT.parents[1] / "config"
    if _main_config_dir.exists():
        os.environ.setdefault("APP_CONFIG_DIR", str(_main_config_dir))

_config_dir = os.environ.get("APP_CONFIG_DIR")
if _config_dir and Path(_config_dir).exists():
    from framework.configs import init_settings

    init_settings(Path(_config_dir))

# 日志降噪（对齐主仓 conftest 口径）
for _name in ["sqlalchemy", "sqlalchemy.engine", "alembic"]:
    logging.getLogger(_name).setLevel(logging.WARNING)
    logging.getLogger(_name).propagate = False
logging.basicConfig(level=logging.WARNING, force=True)


def _check_postgres_available(settings):
    """同步检测 PostgreSQL 服务是否可用（镜像主仓 conftest 同名实现）"""
    try:
        # 从 URL 中提取 host 和 port
        url = settings.sqlalchemy.url
        # postgresql+asyncpg://admin:password@host:port/database
        parts = url.split("@")[1].split("/")[0].split(":")
        host = parts[0]
        port = int(parts[1]) if len(parts) > 1 else 5432

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2)
        result = sock.connect_ex((host, port))
        sock.close()
        return result == 0
    except Exception:
        return False


@pytest.fixture(scope="session")
def integration_settings():
    """返回已加载的集成测试配置（session 级别）"""
    from framework.configs import get_settings

    return get_settings()


@pytest.fixture(autouse=True)
def _reset_app_user_context():
    """每用例复位 framework.common.ctx 用户上下文（镜像主仓 conftest 同名 autouse）"""
    from framework.common import ctx as app_ctx

    app_ctx.clear_context()
    yield
    app_ctx.clear_context()


@pytest.fixture(scope="session")
def postgres_available(integration_settings):
    """检测 PostgreSQL 服务是否可用（session 级别，同步检测）"""
    return _check_postgres_available(integration_settings)


@pytest_asyncio.fixture
async def postgres_engine(integration_settings, postgres_available):
    """PostgreSQL 引擎 fixture（function 作用域，镜像主仓 conftest 同名实现）"""
    if not postgres_available:
        pytest.skip("PostgreSQL 服务不可用")

    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(
        integration_settings.sqlalchemy.url,
        echo=integration_settings.sqlalchemy.echo,
        pool_pre_ping=True,
        poolclass=NullPool,
    )

    yield engine

    try:
        await engine.dispose()
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _isolate_engine_side_effects(monkeypatch):
    """镜像 module.py 的进程级登记并桩掉引擎写路径外部副作用（主仓 tests/ontology/conftest 同名迁移）"""
    from ontology.services.entity.entity_registrations import (
        register_ontology_entity_registrations,
    )
    from ontology.services.entity.entity_write_observers import (
        ENTITY_WRITE_OBSERVERS_ONTOLOGY,
    )
    from ontology.services.search import embedding_service as es

    from framework.entity import observers as entity_observers
    from framework.entity import repository as er

    register_ontology_entity_registrations()

    stub_publisher = MagicMock()
    stub_publisher.publish = AsyncMock()
    monkeypatch.setattr(er, "event_publisher", stub_publisher)
    # 观察者按生产三元组镜像（隔离：用例内改动不外泄）；嵌入/图谱投递经
    # 下方模块属性桩生效（观察者调用期惰性 import）
    monkeypatch.setattr(
        entity_observers, "ENTITY_WRITE_OBSERVERS", list(ENTITY_WRITE_OBSERVERS_ONTOLOGY)
    )

    async def noop_submit(session, entity_type, entity_id):
        return None

    monkeypatch.setattr(es, "submit_embedding_task", noop_submit)

    from ontology.listeners.services.queue import graph_projection_consumer as gpc

    monkeypatch.setattr(gpc, "submit_graph_projection_task", noop_submit)
    yield
