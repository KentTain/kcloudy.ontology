<script setup lang="ts">
/**
 * ontology 模块布局壳：承载子路由出口 + 领域智能体浮层面板（E4.1：
 * 页内嵌会话形态，不跳转 /hermes/chat；source="ontology" 域内隔离）。
 * provide common MessageBox 实例（om 组件域 useMessageBox 消费；
 * provider 落模块壳而非全局 App.vue，作用域收敛在本模块）。
 */
import { provide, ref } from "vue";

import { MessageBox } from "@/components";
import DomainAgentPanel from "@/ontology/components/agent/DomainAgentPanel.vue";
import { MESSAGE_BOX_KEY, type MessageBoxInstance } from "@/ontology/composables/useMessageBox";

const messageBoxRef = ref<MessageBoxInstance>();

provide(MESSAGE_BOX_KEY, messageBoxRef);
</script>

<template>
  <div class="h-full min-h-0">
    <router-view />
    <DomainAgentPanel />
    <MessageBox ref="messageBoxRef" />
  </div>
</template>
