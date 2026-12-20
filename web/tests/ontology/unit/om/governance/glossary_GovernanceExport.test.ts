/**
 * 治理知识导出下拉单元测试（缺口③：glossary 页挂点）
 *
 * 权限门控（kind→既有读码）：无任一权限不渲染入口；部分权限时仅可见项
 * 可点；点击可见项 emit exportKnowledge(kind)。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it } from "vitest";

import { useUserStore } from "@/framework/stores";
import GlossaryDetails from "@/ontology/components/om/governance/glossary/GlossaryDetails.vue";

function setPermissions(permissions: string[]) {
  useUserStore().setUserInfo({
    id: "user-1",
    username: "user-1",
    nickname: "user-1",
    roles: [],
    permissions,
  });
}

function mountDetails() {
  return mount(GlossaryDetails, {
    props: {
      glossary: {
        id: "g-1",
        name: "业务术语",
        fullyQualifiedName: "业务术语",
        displayName: "业务术语",
      } as never,
    },
    attachTo: document.body,
  });
}

async function openMenu() {
  (
    document.body.querySelector('[data-testid="governance-export-trigger"]') as HTMLElement | null
  )?.click();
  await flushPromises();
}

describe("GlossaryDetails 导出治理知识（缺口③）", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    document.body.innerHTML = "";
  });

  it("无任一治理面读权限时不渲染导出入口", async () => {
    setPermissions(["ontology:other:read"]);
    const wrapper = mountDetails();
    await flushPromises();

    expect(document.body.querySelector('[data-testid="governance-export-trigger"]')).toBeNull();
    wrapper.unmount();
  });

  it("全权限：三项 kind 均可选，点击 emit exportKnowledge", async () => {
    setPermissions(["ontology:glossary:read", "ontology:asset:read", "ontology:quality:read"]);
    const wrapper = mountDetails();
    await flushPromises();
    await openMenu();

    for (const kind of ["glossary", "table_schema", "quality_runbook"]) {
      const item = document.body.querySelector(`[data-testid="governance-export-${kind}"]`);
      expect(item, `export item ${kind} 应渲染`).toBeTruthy();
      expect(item?.getAttribute("aria-disabled")).toBeFalsy();
    }

    (
      document.body.querySelector(
        '[data-testid="governance-export-glossary"]'
      ) as HTMLElement | null
    )?.click();
    await flushPromises();

    expect(wrapper.emitted("exportKnowledge")).toEqual([["glossary"]]);
    wrapper.unmount();
  });

  it("部分权限：无权限项禁用、有权限项可用", async () => {
    setPermissions(["ontology:glossary:read"]);
    const wrapper = mountDetails();
    await flushPromises();
    await openMenu();

    const glossaryItem = document.body.querySelector('[data-testid="governance-export-glossary"]');
    const tableItem = document.body.querySelector('[data-testid="governance-export-table_schema"]');
    expect(glossaryItem?.getAttribute("aria-disabled")).toBeFalsy();
    // reka-ui 禁用项渲染 aria-disabled="true"（radix 数据属性风格）
    expect(tableItem?.getAttribute("aria-disabled")).toBe("true");

    (tableItem as HTMLElement | null)?.click();
    await flushPromises();
    expect(wrapper.emitted("exportKnowledge")).toBeUndefined();

    (glossaryItem as HTMLElement | null)?.click();
    await flushPromises();
    expect(wrapper.emitted("exportKnowledge")).toEqual([["glossary"]]);
    wrapper.unmount();
  });
});
