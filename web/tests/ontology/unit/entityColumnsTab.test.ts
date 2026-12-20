/**
 * 列定义 tab 单元测试（C2 任务 4.1）
 * 列列表渲染（名称/类型/约束徽章/描述）与空列收尾
 */

import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import EntityColumnsTab from "@/ontology/components/detail/EntityColumnsTab.vue";

describe("EntityColumnsTab 列定义 tab", () => {
  it("渲染列名/类型/约束徽章/描述", async () => {
    const wrapper = mount(EntityColumnsTab, {
      props: {
        columns: [
          { name: "id", dataType: "BIGINT", constraint: "PRIMARY_KEY", description: "主键" },
          { name: "user_id", dataType: "VARCHAR", constraint: null as unknown as string },
          { name: "created_at", dataType: "TIMESTAMP" },
        ],
      },
    });
    await flushPromises();

    const text = wrapper.text();
    expect(text).toContain("列名");
    expect(text).toContain("id");
    expect(text).toContain("BIGINT");
    expect(text).toContain("PRIMARY_KEY");
    expect(text).toContain("user_id");
    expect(text).toContain("VARCHAR");
    expect(text).toContain("created_at");
    expect(wrapper.find('[data-testid="columns-tab"]').exists()).toBe(true);
  });

  it("空列时表格收尾不报错", () => {
    const wrapper = mount(EntityColumnsTab, { props: { columns: [] } });
    expect(wrapper.find('[data-testid="columns-tab"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("总条数：0");
  });
});
