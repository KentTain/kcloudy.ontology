<script setup lang="ts">
/**
 * DomainAgentPanel —— ontology 域领域智能体浮层面板（E4.1 嵌入形态）
 *
 * 挂在 OntologyModuleLayout：ontology 全域页面右下角浮动开关，展开
 * 域中立 AgentChatPanel（source="ontology" 域内会话隔离 +
 * profile="ontology-expert" 租户公共领域智能体预选，E3.2 种子下发）。
 * 领域能力（E2.1 agent 工具面）经 ai 接口库注册为 api-tools 工具集，
 * 档案 toolsets 白名单钉住该集（装配=注册表∩白名单−租户禁用）。
 */
import { Bot, X } from "lucide-vue-next";
import { ref } from "vue";
import { Button } from "@/components";
import { AgentChatPanel } from "@/components/chat";

const open = ref(false);
</script>

<template>
  <!-- 浮动开关（ontology 全域可见；面板展开时收起为关闭钮） -->
  <Button
    v-if="!open"
    variant="default"
    size="icon"
    class="fixed right-6 bottom-6 z-40 size-12 rounded-full shadow-lg"
    data-testid="ontology-agent-fab"
    title="本体领域专家"
    @click="open = true"
  >
    <Bot class="size-5" />
  </Button>

  <!-- 展开面板：固定右下浮层（不侵入页面布局流） -->
  <div
    v-else
    class="fixed right-6 bottom-6 z-40 flex h-[70vh] w-[min(560px,calc(100vw-3rem))] flex-col overflow-hidden rounded-xl border bg-background shadow-xl"
    data-testid="ontology-agent-panel"
  >
    <div class="flex shrink-0 items-center justify-between border-b px-2 py-1">
      <span class="px-2 text-xs text-muted-foreground">ontology 域内会话</span>
      <Button
        variant="ghost"
        size="icon"
        class="size-7"
        data-testid="ontology-agent-close"
        @click="open = false"
      >
        <X class="size-4" />
      </Button>
    </div>
    <div class="min-h-0 flex-1 p-2">
      <AgentChatPanel
        source="ontology"
        profile="ontology-expert"
        title="本体领域专家"
        placeholder="问点什么？如：查一下某张表的血缘…"
        floating-session-list
      />
    </div>
  </div>
</template>
