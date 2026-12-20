/**
 * 本体应用上下文 Store（双中心改造批 A6/B1）
 *
 * 本体中心全部工作区页面共享当前应用（对齐 alon 共享应用上下文）：
 * - currentName 为应用稳定标识（name），API 层经 wsPath 读取拼路径
 * - 候选懒加载；选择器离开 console 子树时 clear，路由 detail 应用优先
 */
import { defineStore } from "pinia";
import { computed, ref } from "vue";

import {
  listOntologyApplications,
  type OntologyApplication,
} from "@/ontology/api/governance/workspaceApplications";

export const useOntologyApplicationStore = defineStore("ontology-application", () => {
  const currentName = ref<string>("default");
  const applications = ref<OntologyApplication[]>([]);
  const loaded = ref(false);
  const loading = ref(false);
  const error = ref("");

  const currentApplication = computed(
    () => applications.value.find((item) => item.name === currentName.value) ?? null
  );

  async function load(force = false): Promise<OntologyApplication[]> {
    if (!force && (loaded.value || loading.value)) return applications.value;
    loading.value = true;
    error.value = "";
    try {
      const response = await listOntologyApplications({ limit: 1000 });
      applications.value = response.data;
      loaded.value = true;
      // 刷新后保留仍有效的选择；失效回落第一项（默认应用兜底）
      if (!applications.value.some((item) => item.name === currentName.value)) {
        currentName.value = applications.value[0]?.name ?? "default";
      }
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : String(cause);
    } finally {
      loading.value = false;
    }
    return applications.value;
  }

  function ensureApplications(): Promise<OntologyApplication[]> {
    return load(false);
  }

  function switchApplication(name: string): void {
    currentName.value = name;
  }

  function clear(): void {
    currentName.value = "default";
    applications.value = [];
    loaded.value = false;
    error.value = "";
  }

  function invalidate(): void {
    loaded.value = false;
  }

  return {
    currentName,
    applications,
    loaded,
    loading,
    error,
    currentApplication,
    load,
    ensureApplications,
    switchApplication,
    clear,
    invalidate,
  };
});
