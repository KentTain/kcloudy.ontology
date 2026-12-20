"""Ontology E2E 后端起服 helper（C1 进程内 uvicorn 冒烟先例沉淀）。

供 web/vue Playwright E2E（ontology 金路径/冒烟）复用：以进程内 uvicorn 起
全量应用并阻塞运行。全量 app 为 OntologyModule 单模块起服的功能超集——

- OntologyModule 路由随模块装配挂载（/ontology/api/v1/*）
- 任务存储 provider 由 iam setup 注册（缺省实体创建会 500）
- E2E 登录态 fixture 依赖 iam console 登录端点（/api/iam/console/v1/auth/login），
  OntologyModule 单模块路由不含该端点，故起全量 app
- 启动钩子完成 auto-migrate + seed（application-local.yml auto_migrate=true）

用法：

    cd server/python && uv run python tests/ontology/e2e/e2e_backend_server.py \
        [--host 127.0.0.1] [--port 8080]

就绪判定：另开终端 `curl -sf http://127.0.0.1:8080/health` 返回 200 后再跑
Playwright（uvicorn 在 lifespan 启动链完成后才开始监听）。
"""

from __future__ import annotations

import argparse
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[3]
CONFIG_DIR = SERVER_DIR.parent / "config"


def main() -> None:
    parser = argparse.ArgumentParser(description="Ontology E2E 后端起服")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    from framework.configs import init_settings

    init_settings(CONFIG_DIR)

    import uvicorn

    from application_web import app

    print(f"[e2e-backend] serving application_web on {args.host}:{args.port}", flush=True)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
