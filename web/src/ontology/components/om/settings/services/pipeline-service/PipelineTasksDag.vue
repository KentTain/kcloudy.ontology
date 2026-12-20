<template>
  <div class="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden">
    <div class="flex min-h-40 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="errorMessage">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
        <Button class="mt-3" size="sm" type="button" variant="outline" @click="loadTasks">重试</Button>
      </div>
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!tasks.length">
      <div>
        <InboxIcon class="mx-auto size-8 text-muted-foreground" />
        <p class="mt-2 text-sm text-muted-foreground">摄取执行未写入任务清单（H1）：任务编排暂缺。</p>
      </div>
    </div>

    <!-- 无依赖字段：退化为任务表格 -->
    <div class="overflow-hidden rounded-lg border" v-else-if="!hasDependencies">
      <div class="grid grid-cols-[1fr_1fr_2fr] gap-3 border-b bg-muted/30 px-4 py-2 text-xs font-medium text-muted-foreground">
        <span>任务名</span>
        <span>显示名</span>
        <span>描述</span>
      </div>
      <div
        class="grid grid-cols-[1fr_1fr_2fr] gap-3 border-b px-4 py-2.5 text-sm last:border-b-0"
        :key="task.name"
        v-for="task in tasks">
        <span class="truncate font-medium" :title="task.name">{{ task.name }}</span>
        <span class="truncate text-muted-foreground">{{ task.displayName || "-" }}</span>
        <span class="truncate text-muted-foreground" :title="task.description ?? ''">{{ task.description || "-" }}</span>
      </div>
    </div>

    <!-- 依赖树（纯 CSS 连线）：根任务起按下游逐层展开 -->
    <div class="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto pr-1" v-else>
      <PipelineTaskNode
        :key="root.name"
        :task="root"
        v-for="root in rootTasks" />
    </div>
  </div>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, InboxIcon, Loader2Icon } from "@lucide/vue";
import { computed, defineComponent, h, ref, watch } from "vue";

import { Badge, Button } from "@/components";
import { type PipelineTaskItem, metadataClient } from "@/ontology/api/om";

const props = defineProps<{
  fqn: string;
}>();

const loading = ref(false);
const errorMessage = ref("");
const tasks = ref<PipelineTaskItem[]>([]);
let loadId = 0;

watch(
  () => props.fqn,
  () => {
    void loadTasks();
  },
  { immediate: true }
);

async function loadTasks() {
  if (!props.fqn) {
    return;
  }
  const id = ++loadId;
  loading.value = true;
  errorMessage.value = "";
  try {
    const response = await metadataClient.api.pipeline.getPipelineTasks(props.fqn);
    if (id !== loadId) {
      return;
    }
    tasks.value = response.data ?? [];
  } catch (error) {
    if (id !== loadId) {
      return;
    }
    errorMessage.value = error instanceof Error ? error.message : "任务清单加载失败";
  } finally {
    if (id === loadId) {
      loading.value = false;
    }
  }
}

/** 下游任务名全集（onSuccess/onFailure 合并去重） */
const downstreamByTask = computed(() => {
  const map = new Map<string, string[]>();
  const names = new Set(tasks.value.map((task) => task.name));
  for (const task of tasks.value) {
    const downstream = [
      ...(Array.isArray(task.onSuccess) ? task.onSuccess : []),
      ...(Array.isArray(task.onFailure) ? task.onFailure : []),
    ]
      .map((item) => (typeof item === "string" ? item : String((item as { name?: string })?.name ?? "")))
      .filter((name) => name && names.has(name));
    map.set(task.name, [...new Set(downstream)]);
  }
  return map;
});

const hasDependencies = computed(() =>
  [...downstreamByTask.value.values()].some((children) => children.length > 0)
);

/**
 * 生成树子表：BFS 自根起为每个下游任务分配唯一父节点（多父/环安全——
 * 环上任务被首个到达者认领后不再重复入队），树形展开即 DAG 静态近似
 */
const treeChildren = computed(() => {
  const byName = new Map(tasks.value.map((task) => [task.name, task]));
  const map = new Map<string, PipelineTaskItem[]>();
  const visited = new Set<string>(rootTasks.value.map((task) => task.name));
  const queue = [...rootTasks.value.map((task) => task.name)];
  while (queue.length) {
    const name = queue.shift() ?? "";
    const children = (downstreamByTask.value.get(name) ?? [])
      .filter((child) => !visited.has(child))
      .map((child) => {
        visited.add(child);
        queue.push(child);
        return byName.get(child);
      })
      .filter((task): task is PipelineTaskItem => Boolean(task));
    if (children.length) {
      map.set(name, children);
    }
  }
  return map;
});

const rootTasks = computed(() => {
  const referenced = new Set<string>();
  for (const children of downstreamByTask.value.values()) {
    for (const name of children) {
      referenced.add(name);
    }
  }
  const roots = tasks.value.filter((task) => !referenced.has(task.name));
  // 纯环任务图无自然根：取首个任务作展开起点，避免编排区空白
  return roots.length ? roots : tasks.value.slice(0, 1);
});

function childrenOf(name: string): PipelineTaskItem[] {
  return treeChildren.value.get(name) ?? [];
}

/** 任务节点卡 + CSS 肘形连线（不引入图库；环/多父以 visited 防重，重复引用标注提示） */
const PipelineTaskNode = defineComponent({
  name: "PipelineTaskNode",
  props: {
    task: { type: Object as () => PipelineTaskItem, required: true },
  },
  setup(nodeProps) {
    return () => {
      const children = childrenOf(nodeProps.task.name);
      return h("div", { class: "flex flex-col gap-2" }, [
        h("div", { class: "flex flex-wrap items-center gap-2" }, [
          h(Badge, { class: "h-6 px-2 leading-5 rounded-lg", variant: "secondary" }, () =>
            nodeProps.task.displayName || nodeProps.task.name
          ),
          h(
            "span",
            { class: "text-xs text-muted-foreground", title: nodeProps.task.description ?? "" },
            nodeProps.task.description || nodeProps.task.name
          ),
        ]),
        children.length
          ? h(
              "div",
              { class: "ml-4 flex flex-col gap-2 border-l border-dashed pl-4" },
              children.map((child) => h(PipelineTaskNode, { key: child.name, task: child }))
            )
          : null,
      ]);
    };
  },
});
</script>
