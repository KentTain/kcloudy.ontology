/**
 * 方案1: Provide/Inject + Composable
 * 使用 Vue 原生的 provide/inject 机制实现全局 MessageBox
 */

import { inject, type Ref } from "vue";

import type { MessageBoxOptions } from "@/components";

/**
 * MessageBox 实例的 Injection Key
 */
export const MESSAGE_BOX_KEY = Symbol("messageBox");

/**
 * 获取全局 MessageBox 实例
 *
 * @example
 * ```vue
 * <script setup>
 * const messageBox = useMessageBox();
 *
 * function showConfirm() {
 *   messageBox.value?.open({
 *     title: "确认删除",
 *     type: "warning",
 *     content: "删除后无法恢复"
 *   });
 * }
 * </script>
 * ```
 */
export function useMessageBox(): Ref<MessageBoxInstance> {
  const messageBox = inject<Ref<MessageBoxInstance>>(MESSAGE_BOX_KEY);

  if (!messageBox) {
    throw new Error("[useMessageBox] MessageBox 实例未找到，请确保在 App.vue 中 provide。");
  }

  return messageBox;
}

/**
 * MessageBox 实例接口
 */
export interface MessageBoxInstance {
  close: () => void;
  open: (options?: MessageBoxOptions) => void;
}
