import { type Component, computed, defineAsyncComponent, defineComponent, h } from "vue";
import { useRoute } from "vue-router";

/**
 * 设置域薄壳页生成器。
 *
 * Alon 的 custom-properties 23 页为同构薄壳（组件 + 单 prop），不逐文件
 * 搬运——路由内联生成渲染包装，组件本体单例复用。
 * 2026-11-02：服务薄壳随配置中心退役移除（服务列表迁连接库左右分栏页）。
 */

export function propPage(
  loader: () => Promise<{ default: Component }>,
  props: Record<string, unknown>
): Component {
  return defineAsyncComponent(async () => {
    const mod = await loader();
    const Comp = mod.default;
    return defineComponent({
      name: `${(Comp as { name?: string }).name ?? "Settings"}Shell`,
      setup() {
        return () => h(Comp, props);
      },
    });
  });
}

export const CUSTOM_PROPERTY_PAGES: Record<string, string> = {
  "api-collections": "apiCollection",
  "api-endpoints": "apiEndpoint",
  chart: "chart",
  column: "tableColumn",
  container: "container",
  "dashboard-data-model": "dashboardDataModel",
  dashboard: "dashboard",
  "data-product": "dataProduct",
  "database-schema": "databaseSchema",
  database: "database",
  directory: "directory",
  domain: "domain",
  file: "file",
  "glossary-term": "glossaryTerm",
  metric: "metric",
  "ml-model": "mlmodel",
  pipeline: "pipeline",
  "search-index": "searchIndex",
  spreadsheet: "spreadsheet",
  "stored-procedures": "storedProcedure",
  table: "table",
  topic: "topic",
  worksheet: "worksheet",
};

/**
 * 动态段薄壳：从 route.params[keyParam] 取值映射为组件 prop（自定义属性 23 类）。
 * 未映射值渲染空壳（直接输入 URL 时降级为空白页）。
 */
export function settingsKeyedPage(
  loader: () => Promise<{ default: Component }>,
  keyParam: string,
  propName: string,
  map?: Record<string, string>
): Component {
  return defineAsyncComponent(async () => {
    const mod = await loader();
    const Comp = mod.default;
    return defineComponent({
      name: "SettingsKeyedShell",
      setup() {
        const route = useRoute();
        const value = computed(() => {
          const raw = String(route.params[keyParam] ?? "");
          const mapped = map ? map[raw] : raw;
          return mapped ?? "";
        });
        return () => (value.value ? h(Comp, { [propName]: value.value }) : null);
      },
    });
  });
}
