/**
 * 工作区语义查询面板单元测试（T15）：
 * 三面板（语义查询/关系路径/证据链）的表单校验（缺项不发请求）、
 * 请求 payload（camelCase 契约）、结果渲染（扁平化命中行/路径链/三元组）。
 */

import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/governance/workspaceQuery", () => ({
  querySemantic: vi.fn(),
  explainRelationship: vi.fn(),
  explainEntity: vi.fn(),
}));

vi.mock("@/framework/utils/feedback", () => ({
  confirmAction: vi.fn(async () => true),
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
}));

import { Select } from "@/components";
import { notifyError } from "@/framework/utils/feedback";
import {
  explainEntity,
  explainRelationship,
  querySemantic,
} from "@/ontology/api/governance/workspaceQuery";
import EntityExplainPanel from "@/ontology/components/governance/EntityExplainPanel.vue";
import RelationshipPathPanel from "@/ontology/components/governance/RelationshipPathPanel.vue";
import SemanticQueryPanel from "@/ontology/components/governance/SemanticQueryPanel.vue";

describe("SemanticQueryPanel 语义查询面板（T15）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("空关键词不发请求并提示", async () => {
    const wrapper = mount(SemanticQueryPanel);
    await wrapper.find('[data-testid="semantic-query-submit"]').trigger("click");
    expect(querySemantic).not.toHaveBeenCalled();
    expect(wrapper.find('[data-testid="semantic-query-error"]').text()).toContain("关键词");
    wrapper.unmount();
  });

  it("单跳查询发送 camelCase payload 并渲染命中行", async () => {
    vi.mocked(querySemantic).mockResolvedValue({
      query: "客户",
      entityType: null,
      multiHop: false,
      returnedCount: 1,
      results: [{ entity: "c1", entityType: "Class", name: "Customer", description: "客户" }],
    });
    const wrapper = mount(SemanticQueryPanel);
    await wrapper.find('[data-testid="semantic-query-input"] input').setValue("客户");
    await wrapper.find('[data-testid="semantic-query-submit"]').trigger("click");
    await flushPromises();
    expect(querySemantic).toHaveBeenCalledWith({
      query: "客户",
      entityType: null,
      multiHop: false,
      maxHops: undefined,
      includeShared: true,
    });
    const row = wrapper.find('[data-testid="semantic-hit-row"]');
    expect(row.text()).toContain("Class");
    expect(row.text()).toContain("Customer");
    wrapper.unmount();
  });

  it("切换多跳模式后 payload 携带跳数并渲染路径链", async () => {
    vi.mocked(querySemantic).mockResolvedValue({
      query: "客户",
      entityType: null,
      multiHop: true,
      maxHops: 2,
      returnedCount: 1,
      results: [
        {
          start: "c1",
          startType: "Class",
          end: "c2",
          hopCount: 1,
          edges: [{ predicate: "subClassOf", node: "c2" }],
        },
      ],
    });
    const wrapper = mount(SemanticQueryPanel);
    const selects = wrapper.findAllComponents(Select);
    expect(selects.length).toBe(1);
    await (selects[0] as unknown as VueWrapper).vm.$emit("update:modelValue", "multi");
    await flushPromises();
    expect(wrapper.findAllComponents(Select).length).toBe(2);
    await wrapper.find('[data-testid="semantic-query-input"] input').setValue("客户");
    await wrapper.find('[data-testid="semantic-query-submit"]').trigger("click");
    await flushPromises();
    expect(querySemantic).toHaveBeenCalledWith({
      query: "客户",
      entityType: null,
      multiHop: true,
      maxHops: 2,
      includeShared: true,
    });
    const row = wrapper.find('[data-testid="semantic-multihop-row"]');
    expect(row.text()).toContain("c1");
    expect(row.text()).toContain("subClassOf");
    expect(row.text()).toContain("c2");
    wrapper.unmount();
  });
});

describe("RelationshipPathPanel 关系路径面板（T15）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("缺起点不发请求并提示", async () => {
    const wrapper = mount(RelationshipPathPanel);
    await wrapper.find('[data-testid="rel-path-submit"]').trigger("click");
    expect(explainRelationship).not.toHaveBeenCalled();
    expect(wrapper.find('[data-testid="rel-path-error"]').text()).toContain("起点");
    wrapper.unmount();
  });

  it("渲染路径摘要与边明细（inverse 反向呈现 + 断言徽标）", async () => {
    vi.mocked(explainRelationship).mockResolvedValue({
      from: "a",
      to: "c",
      maxHops: 2,
      pathCount: 1,
      paths: [
        {
          hops: 2,
          summary: "-[owns]-> <-[owned_by]-",
          edges: [
            {
              subject: "a",
              predicate: "https://kcloudy.ai/x/owns",
              object: "b",
              direction: "forward",
              asserted: true,
            },
            {
              subject: "c",
              predicate: "https://kcloudy.ai/x/owned_by",
              object: "b",
              direction: "inverse",
              asserted: true,
            },
          ],
        },
      ],
    });
    const wrapper = mount(RelationshipPathPanel);
    await wrapper.find('[data-testid="rel-path-from"] input').setValue("a");
    await wrapper.find('[data-testid="rel-path-to"] input').setValue("c");
    await wrapper.find('[data-testid="rel-path-submit"]').trigger("click");
    await flushPromises();
    expect(explainRelationship).toHaveBeenCalledWith({
      from: "a",
      to: "c",
      maxHops: 2,
      includeShared: true,
    });
    const edges = wrapper.findAll('[data-testid="rel-path-edge"]');
    expect(edges[0].text()).toContain("a -[owns]-> b");
    expect(edges[1].text()).toContain("b <-[owned_by]- c");
    expect(wrapper.find('[data-testid="rel-path-item"]').text()).toContain("断言");
    wrapper.unmount();
  });

  it("无路径时渲染空态提示", async () => {
    vi.mocked(explainRelationship).mockResolvedValue({
      from: "a",
      to: "b",
      maxHops: 1,
      paths: [],
      pathCount: 0,
    });
    const wrapper = mount(RelationshipPathPanel);
    await wrapper.find('[data-testid="rel-path-from"] input').setValue("a");
    await wrapper.find('[data-testid="rel-path-to"] input').setValue("b");
    await wrapper.find('[data-testid="rel-path-submit"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-testid="rel-path-results"]').text()).toContain("未找到");
    wrapper.unmount();
  });
});

describe("EntityExplainPanel 证据链面板（T15）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("空实体不发请求并提示", async () => {
    const wrapper = mount(EntityExplainPanel);
    await wrapper.find('[data-testid="explain-submit"]').trigger("click");
    expect(explainEntity).not.toHaveBeenCalled();
    expect(wrapper.find('[data-testid="explain-error"]').text()).toContain("实体引用");
    wrapper.unmount();
  });

  it("渲染断言三元组与计数徽标", async () => {
    vi.mocked(explainEntity).mockResolvedValue({
      entity: "e",
      assertedTriples: [
        {
          subject: "e",
          predicate: "http://www.w3.org/2000/01/rdf-schema#label",
          object: "客户",
        },
      ],
      inferredTriples: [],
      assertedCount: 1,
      inferredCount: 0,
      truncated: false,
    });
    const wrapper = mount(EntityExplainPanel);
    await wrapper.find('[data-testid="explain-entity-input"] input').setValue("e");
    await wrapper.find('[data-testid="explain-submit"]').trigger("click");
    await flushPromises();
    expect(explainEntity).toHaveBeenCalledWith({ entity: "e", includeShared: true });
    const triple = wrapper.find('[data-testid="explain-triple"]');
    expect(triple.text()).toContain("label");
    expect(triple.text()).toContain("客户");
    expect(wrapper.find('[data-testid="explain-results"]').text()).toContain("断言 1");
    wrapper.unmount();
  });

  it("接口失败时 notifyError 呈现", async () => {
    vi.mocked(explainEntity).mockRejectedValue(new Error("实体在工作区图中无语句: e"));
    const wrapper = mount(EntityExplainPanel);
    await wrapper.find('[data-testid="explain-entity-input"] input').setValue("e");
    await wrapper.find('[data-testid="explain-submit"]').trigger("click");
    await flushPromises();
    expect(notifyError).toHaveBeenCalled();
    wrapper.unmount();
  });
});
