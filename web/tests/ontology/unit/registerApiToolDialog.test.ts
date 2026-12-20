/**
 * 注册为智能体工具弹窗单元测试（缺口①：目录资产 → 可执行工具）
 *
 * 四场景：打开预填（code slug 化/名称/描述、URL 取连接配置）/
 * 缺 openAPISchemaURL 禁用提交 / 提交体带 origin+include_tags（集合收窄）/
 * 接口报错走 toast.error 不关弹窗。Dialog 内容 teleport 到 body，
 * 经 document.body 查询（ontologyPackDialog 先例）。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("vue-router", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("vue-sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn() },
}));

vi.mock("@/ai/api/apiTool", () => ({
  importApiTool: vi.fn(),
}));

import { toast } from "vue-sonner";
import { importApiTool } from "@/ai/api/apiTool";
import RegisterApiToolDialog from "@/ontology/components/om/settings/services/api-service/RegisterApiToolDialog.vue";

const mockedImport = vi.mocked(importApiTool);

function makeService(overrides: Record<string, unknown> = {}) {
  return {
    name: "PetStore API",
    displayName: "宠物商店",
    description: "宠物商店示例服务",
    fullyQualifiedName: "petstore_api",
    connection: {
      config: {
        openAPISchemaConnection: { openAPISchemaURL: "https://api.example.com/openapi.json" },
      },
    },
    ...overrides,
  } as never;
}

function query(testId: string): HTMLElement {
  const el = document.body.querySelector(`[data-testid="${testId}"]`);
  expect(el, `element ${testId} 应渲染`).toBeTruthy();
  return el as HTMLElement;
}

async function mountDialog(service = makeService(), collections: string[] = []) {
  const wrapper = mount(RegisterApiToolDialog, {
    props: { collections, open: true, service },
    attachTo: document.body,
  });
  await flushPromises();
  await flushPromises();
  return wrapper;
}

/** 点击后留宏任务边界：vee-validate 异步校验链跨微任务轮次，仅 flushPromises 不够 */
async function clickBody(testId: string) {
  query(testId).click();
  await flushPromises();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await flushPromises();
}

describe("RegisterApiToolDialog 注册为智能体工具", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
  });

  it("打开时预填：code 由服务名 slug 化，名称取显示名，URL 取连接配置", async () => {
    await mountDialog();

    expect((query("register-api-tool-code") as HTMLInputElement).value).toBe("petstore-api");
    expect((query("register-api-tool-name") as HTMLInputElement).value).toBe("宠物商店");
    expect(document.body.textContent).toContain("https://api.example.com/openapi.json");
  });

  it("连接缺少 openAPISchemaURL 时禁用提交", async () => {
    const service = makeService({ connection: { config: {} } });
    await mountDialog(service);

    expect((query("register-api-tool-submit") as HTMLButtonElement).disabled).toBe(true);
    expect(mockedImport).not.toHaveBeenCalled();
  });

  it("提交体带 origin 引用与选中的 include_tags（凭证双轨：auth=none）", async () => {
    mockedImport.mockResolvedValueOnce({ data: { id: "tool-1" } } as never);
    await mountDialog(makeService(), ["pets", "stores"]);

    await clickBody("register-api-tool-tag-pets");
    await clickBody("register-api-tool-submit");
    // vee-validate 异步校验链完成晚于微任务冲刷，轮询等待提交生效
    await vi.waitFor(() => {
      if (mockedImport.mock.calls.length === 0) {
        throw new Error("importApiTool 未被调用");
      }
    });

    expect(mockedImport).toHaveBeenCalledTimes(1);
    const payload = mockedImport.mock.calls[0][0];
    expect(payload).toMatchObject({
      auth: { auth_type: "none" },
      code: "petstore-api",
      include_tags: ["pets"],
      name: "宠物商店",
      origin: { module: "ontology", service_fqn: "petstore_api" },
      url: "https://api.example.com/openapi.json",
    });
    expect(toast.success).toHaveBeenCalled();
  });

  it("注册失败提示错误信息且不关闭弹窗", async () => {
    mockedImport.mockRejectedValueOnce({
      response: { data: { msg: "工具编码已存在" } },
    });
    const wrapper = await mountDialog();

    await clickBody("register-api-tool-submit");
    await vi.waitFor(() => {
      if (!vi.mocked(toast.error).mock.calls.length) {
        throw new Error("toast.error 未被调用");
      }
    });

    expect(toast.error).toHaveBeenCalledWith("工具编码已存在");
    expect(wrapper.emitted("update:open")).toBeUndefined();
  });
});
