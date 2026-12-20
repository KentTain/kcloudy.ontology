/**
 * 本体中心工作区共享组合式（双中心批 B1，移植 alon use-ontology-workspace）
 *
 * - useOntologyConfirm：项目 MessageBox 统一确认（单实例防并发待决）
 * - useOntologyWorkspace：当前应用名（store 投影）
 * - useOntologyResource：应用作用域资源加载（竞态防护 + 卸载中止）
 * - useOntologyDraftGuard：未保存表单路由离开/更新守卫
 */
import { type ComputedRef, computed, inject, onBeforeUnmount, type Ref, ref, watch } from "vue";
import { onBeforeRouteLeave, onBeforeRouteUpdate } from "vue-router";
import { MESSAGE_BOX_KEY, type MessageBoxInstance } from "@/ontology/composables/useMessageBox";
import { useOntologyApplicationStore } from "@/ontology/stores/ontology-application";

/** 共享确认实例在同一时间只允许一个待决操作。 */
const pendingConfirmations = new WeakSet<MessageBoxInstance>();

export function useOntologyConfirm() {
  const messageBox = inject(MESSAGE_BOX_KEY, ref<MessageBoxInstance>());
  return (title: string, content: string): Promise<boolean> => {
    const instance = messageBox.value;
    if (!instance || pendingConfirmations.has(instance)) return Promise.resolve(false);
    pendingConfirmations.add(instance);
    return new Promise((resolve) => {
      instance.open({
        beforeClose: (action: string, done: () => void) => {
          pendingConfirmations.delete(instance);
          done();
          resolve(action === "confirm");
        },
        content,
        showCancel: true,
        title,
        type: "warning",
      });
    });
  };
}

/** 工作区请求目标取稳定应用名。 */
export function useOntologyWorkspace() {
  const store = useOntologyApplicationStore();
  const application = computed(() => store.currentApplication?.name ?? store.currentName);
  return { application, store } as {
    application: ComputedRef<string>;
    store: ReturnType<typeof useOntologyApplicationStore>;
  };
}

/** 局部加载状态独立，取消和旧响应不会覆盖当前内容。 */
export function useOntologyResource<T>(
  application: Ref<string>,
  fetcher: (name: string, signal: AbortSignal) => Promise<T>
) {
  const data = ref<T>() as Ref<T | undefined>;
  const loading = ref(false);
  const error = ref("");
  let sequence = 0;
  let controller: AbortController | undefined;
  /** 重新读取资源时清除旧结果，保留明确错误。 */
  async function refresh(): Promise<void> {
    const token = ++sequence;
    controller?.abort();
    controller = new AbortController();
    data.value = undefined;
    error.value = "";
    if (!application.value) {
      loading.value = false;
      return;
    }
    loading.value = true;
    try {
      const result = await fetcher(application.value, controller.signal);
      if (token === sequence) data.value = result;
    } catch (cause) {
      if (token === sequence && !controller.signal.aborted)
        error.value = cause instanceof Error ? cause.message : String(cause);
    } finally {
      if (token === sequence) loading.value = false;
    }
  }
  watch(application, refresh, { immediate: true });
  onBeforeUnmount(() => {
    sequence++;
    controller?.abort();
  });
  return { data, error, loading, refresh };
}

/** 未保存表单在路由跳转和应用切换时必须明确放弃。 */
export function useOntologyDraftGuard(dirty: Ref<boolean>, submitting: Ref<boolean>) {
  const confirm = useOntologyConfirm();
  const guard = async () =>
    !submitting.value &&
    (!dirty.value ||
      (await confirm("放弃未保存的修改", "页面或应用即将切换，未保存的输入会被清除。是否继续？")));
  onBeforeRouteLeave(guard);
  onBeforeRouteUpdate(guard);
}
