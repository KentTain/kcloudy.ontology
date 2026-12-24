# kcloudy.ontology

kcloudy 平台的本体（Ontology）项目。

## 仓库定位

本体与元数据中心业务模块独立子仓，目录体例与主仓（kcloudy.ai-platform）一致：`server/` 后端 + `web/` 前端 + `bootstrap/` 独立测试床。通过 git submodule 中性挂载于主仓 `server/python/src/modules/ontology`，主仓经三个 git symlink 将内容映射回原路径（`server/python/src/ontology`、`web/vue/src/ontology`、`web/vue/tests/ontology`），日常开发在主仓挂载点内进行，全链零跳转。

规范入口：[AGENTS.md](AGENTS.md)（定位 / 纪律 / 业务概览 / 文档总览）。

## 远程仓库

- Gitee：`https://gitee.com/kenttian/kcloudy.ontology.git`（origin）
- GitHub：`https://github.com/KentTain/kcloudy.ontology.git`（github）

**指针同步纪律**：改本仓必须「先双推本仓（origin + github）、再 bump 主仓 gitlink」，禁止只做其一。

## 快速开始

```bash
# 独立测试床（隔离基础设施 + 一键自举前后端）
bootstrap/bootstrap.sh
bootstrap/bootstrap.sh --down

# 后端测试（主仓 venv；conftest 布局自适应）
python -m pytest server/tests/ontology/unit -q

# 前端测试（主仓工作区经 symlink）
cd ../kcloudy.ai-platform/web/vue && pnpm exec vitest run tests/ontology
```

## 发布方式

单部署收敛后（2026-12-24，本体中心并入平台单部署），ontology 前后端随主仓镜像发版：本仓 push（origin + github 双远端）→ 主仓 bump gitlink → 主仓 CI 构建镜像（platform-api 已含 ontology/metadata_ingestion 模块；前端单 SPA 双域承载 ont.kcloudy.com 与平台域）→ 主仓流水线滚动。原子仓发布流水线（`.github/workflows/release.yml` 全合一镜像）已退役删除，历史形态见 git。
