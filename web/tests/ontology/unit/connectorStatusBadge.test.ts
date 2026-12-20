/**
 * 连接器就绪徽标单元测试（C5 任务 5.3）
 * ready/missing/未知 三态渲染、title 指引（缺失依赖 + 安装命令）
 */

import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { ConnectorStatus } from "@/ontology/api/catalog/pipeline";
import ConnectorStatusBadge from "@/ontology/components/catalog/ConnectorStatusBadge.vue";

const LEDGER: ConnectorStatus[] = [
  {
    name: "postgres",
    category: "database",
    extras: "postgres",
    status: "ready",
    missingDeps: [],
    installHint: "uv sync --group metadata-ingestion-postgres",
  },
  {
    name: "tableau",
    category: "dashboard",
    extras: "tableau",
    status: "missing",
    missingDeps: ["tableauserverclient"],
    installHint: "uv sync --group metadata-ingestion-tableau",
  },
];

function mountBadge(props: { connector?: string; connectors?: ConnectorStatus[] }) {
  return mount(ConnectorStatusBadge, {
    props: { connectors: LEDGER, ...props },
  });
}

describe("ConnectorStatusBadge 连接器就绪徽标", () => {
  it("ready 连接器渲染就绪徽标", () => {
    const wrapper = mountBadge({ connector: "postgres" });
    expect(wrapper.find('[data-testid="connector-badge-postgres"]').text()).toBe("就绪");
  });

  it("missing 连接器渲染缺依赖徽标且 title 含缺失项与安装命令", () => {
    const wrapper = mountBadge({ connector: "tableau" });
    const badge = wrapper.find('[data-testid="connector-badge-tableau"]');
    expect(badge.text()).toBe("缺依赖");
    expect(badge.attributes("title")).toContain("tableauserverclient");
    expect(badge.attributes("title")).toContain("uv sync --group metadata-ingestion-tableau");
  });

  it("台账未收录的连接器降级为未知", () => {
    const wrapper = mountBadge({ connector: "grafana" });
    expect(wrapper.find('[data-testid="connector-badge-grafana"]').text()).toBe("未知");
  });

  it("未指定连接器渲染未知徽标", () => {
    const wrapper = mountBadge({ connector: undefined });
    expect(wrapper.find('[data-testid="connector-badge-none"]').text()).toBe("未知");
  });

  it("ready 徽标 title 为就绪说明", () => {
    const wrapper = mountBadge({ connector: "postgres" });
    expect(wrapper.find('[data-testid="connector-badge-postgres"]').attributes("title")).toContain(
      "依赖就绪"
    );
  });
});
