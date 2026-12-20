# AGENTS.md

本文件为 ontology 子仓前端测试指南。

## 目录结构

```text
web/tests/ontology/
├── unit/              # 单元测试（143 用例：console/om 组件 + 页面 + composable）
└── e2e/               # Playwright e2e（11 spec：golden-path/治理表单/权限门控/服务连接/走查系列）
```

## 运行

```bash
# unit（主仓工作区，经 symlink 呈现为 web/vue/tests/ontology）
cd {主仓}/web/vue && pnpm exec vitest run tests/ontology

# e2e（独立测试床自举环境）
cd bootstrap/.work/kcloudy.ai-platform/web/vue
E2E_BASE_URL=http://127.0.0.1:15173 pnpm exec playwright test --config tests/ontology/e2e/playwright.config.ts
```

## 测试规则

- unit 走主仓 vitest 配置（环境 jsdom、路径别名 `@/`）；新用例放对应子目录，文件名 `*.test.ts`
- e2e 走独立测试床（bootstrap/bootstrap.sh 自举）；真机走查产物 spec 按域命名（walk-*.spec.ts）
- 断言与竞态防护口径同主仓 tests/AGENTS.md
