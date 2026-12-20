<template>
  <main
    class="flex h-full flex-col bg-background p-4 md:p-5"
    :class="contained ? 'min-h-0 overflow-hidden' : 'overflow-auto'"
  >
    <header class="mb-5 flex shrink-0 flex-wrap items-center justify-between gap-3">
      <div :class="{ 'w-full min-w-0': $slots['title-actions'] }">
        <div :class="{ 'flex items-center justify-between gap-3 overflow-x-auto pb-1': $slots['title-actions'] }">
          <div class="flex min-w-0 shrink-0 items-center gap-3">
            <h1 class="text-xl font-semibold">{{ title }}</h1>
          </div>
          <div class="ml-auto shrink-0" v-if="$slots['title-actions']"><slot name="title-actions" /></div>
        </div>
        <p class="mt-1 max-w-4xl text-sm text-muted-foreground">{{ description }}</p>
      </div>
      <div class="flex flex-wrap gap-2" v-if="$slots.actions"><slot name="actions" /></div>
    </header>
    <div class="flex flex-1 items-center justify-center px-4 py-12" v-if="!collection && !store.loading && !store.error && !store.applications.length">
      <div
        class="flex max-w-sm flex-col items-center gap-3 text-center"
        role="status"
        v-if="!store.loading && !store.error && !store.applications.length"
      >
        <div class="mb-1 flex size-14 items-center justify-center rounded-2xl bg-primary/10 text-primary">
          <Boxes class="size-7" />
        </div>
        <h2 class="text-lg font-semibold">当前还没有本体应用</h2>
        <p class="text-sm leading-6 text-muted-foreground">应先去创建应用，再开始本体建模与数据管理。</p>
        <Button as-child class="mt-2">
          <RouterLink to="/ontology/console/applications">
            去创建应用
            <ArrowRight class="size-4" />
          </RouterLink>
        </Button>
      </div>
      <p class="text-sm text-muted-foreground" role="status" v-else>
        {{ store.error || (store.loading ? "正在加载应用…" : "该应用不存在或无权访问，请重新选择。") }}
      </p>
    </div>
    <div v-else :key="collection ? 'collection' : application" :class="contained ? 'flex min-h-0 flex-1 overflow-hidden' : 'space-y-5'">
      <slot />
    </div>
  </main>
</template>
<script lang="ts" setup>
import { ArrowRight, Boxes } from "lucide-vue-next";
import { RouterLink } from "vue-router";

import { Button } from "@/components";

import { useOntologyWorkspace } from "./use-ontology-workspace";

/**
 * 模块页面共享标题与有效上下文提示；contained 使分栏页面在内容区内滚动。
 * 应用选择器已随应用详情布局改造退役（上下文由详情路由 :name 权威承载）。
 */
defineProps<{
  title: string;
  description: string;
  collection?: boolean;
  contained?: boolean;
}>();
const { store, application } = useOntologyWorkspace();
// 候选加载兜底：详情布局已预载，此处幂等（loaded 守卫）；页内空态提示依赖候选
void store.load();
</script>
