<template>
  <div class="flex h-screen min-h-0 bg-sidebar">
    <aside
      class="hidden w-60 shrink-0 flex-col border-r border-white/8 bg-sidebar px-3 py-5 lg:flex"
      aria-label="本体应用详情导航"
    >
      <div class="mb-4 flex min-w-0 items-center gap-2 px-1">
        <RouterLink
          class="flex size-9 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-background/60 hover:text-foreground"
          title="返回应用列表"
          to="/ontology/console/applications"
        >
          <ArrowLeft class="size-4" />
        </RouterLink>
        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button
              class="min-w-0 flex-1 justify-start bg-transparent px-2 shadow-none hover:bg-background/60 data-[state=open]:bg-background/60"
              size="sm"
              variant="ghost"
              :title="currentTitle"
            >
              <span class="flex min-w-0 flex-col items-start leading-tight">
                <span class="w-full truncate text-sm font-semibold">{{ currentTitle }}</span>
                <span class="w-full truncate font-mono text-[11px] text-muted-foreground">{{ currentName }}</span>
              </span>
              <ChevronDown class="ml-auto size-3.5 shrink-0 text-muted-foreground" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" class="max-h-80 w-64 overflow-y-auto">
            <DropdownMenuItem
              as-child
              v-for="app in store.applications"
              :key="app.name"
            >
              <div
                class="mb-1 cursor-pointer py-2"
                :class="app.name === currentName ? 'bg-accent' : ''"
                @click="switchApplication(app.name)"
              >
                <div class="flex min-w-0 items-center gap-2">
                  <div class="flex size-6 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary">
                    <AppWindow class="size-3.5" />
                  </div>
                  <div class="flex min-w-0 flex-col leading-none">
                    <span class="truncate" :title="app.displayName || app.name">{{ app.displayName || app.name }}</span>
                    <span class="mt-1 truncate font-mono text-xs text-muted-foreground" :title="app.name">{{ app.name }}</span>
                  </div>
                </div>
              </div>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <nav class="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto pb-2">
        <RouterLink
          class="nav-item"
          :class="itemClass(rootItem.path)"
          :to="itemUrl(rootItem.path)"
          :title="rootItem.title"
        >
          <component :is="rootItem.icon" class="size-4 shrink-0" />
          <span class="truncate">{{ rootItem.title }}</span>
        </RouterLink>

        <template v-for="group in visibleGroups" :key="group.label">
          <p class="px-2 pt-3 text-[11px] font-semibold tracking-wide text-muted-foreground">{{ group.label }}</p>
          <RouterLink
            class="nav-item"
            v-for="item in group.items"
            :key="item.path"
            :class="itemClass(item.path)"
            :to="itemUrl(item.path)"
            :title="item.title"
          >
            <component :is="item.icon" class="size-4 shrink-0" />
            <span class="truncate">{{ item.title }}</span>
          </RouterLink>
        </template>
      </nav>
    </aside>

    <main class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-background">
      <!-- 审查修复②：候选未加载完成前不挂子视图，避免以回落应用名发出瞬态 wsPath 请求 -->
      <div v-if="contextReady" class="flex min-h-0 flex-1 flex-col">
        <RouterView />
      </div>
      <div v-else class="flex flex-1 items-center justify-center">
        <p class="text-sm text-muted-foreground" role="status">正在校验应用上下文…</p>
      </div>
    </main>
  </div>
</template>

<script lang="ts" setup>
/**
 * 本体应用详情布局（standalone 独立框架页，对齐 document 文档库详情先例）：
 * 宽侧栏（总览根项 + 建模与数据/推理与治理两组）+ 头部应用切换下拉 + RouterView。
 * 当前应用以路由 :name 为权威源，进入子视图前同步 ontology-application store
 * （wsPath 链路依赖 store 拼请求路径，setup 同步写保证子组件首跑即正确上下文）。
 */
import { AppWindow, ArrowLeft, ChevronDown } from "lucide-vue-next";
import { computed, watch } from "vue";
import { RouterLink, RouterView, useRoute, useRouter } from "vue-router";

import { Button } from "@/components";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useUserStore } from "@/framework/stores";
import { useOntologyApplicationStore } from "@/ontology/stores/ontology-application";

import {
  APPLICATION_DETAIL_BASE,
  applicationDetailGroups,
  applicationDetailRootItem,
  DEFAULT_APPLICATION,
} from "./application-detail-menu";

defineOptions({ name: "OntologyApplicationDetailLayout" });

const BASE = APPLICATION_DETAIL_BASE;

const route = useRoute();
const router = useRouter();
const userStore = useUserStore();
const store = useOntologyApplicationStore();

/** 路由 :name 为权威源（vue-router 已解码，勿再 decodeURIComponent 以免含 % 名称
 *  抛 URIError——审查修复①）：先于子组件 setup 同步进 store（wsPath 依赖）。 */
const currentName = computed(() => String(route.params.name ?? ""));
const currentTitle = computed(
  () => store.currentApplication?.displayName || currentName || "本体应用"
);
/** 校验落定前阻塞子视图：候选已加载且（虚拟默认应用或候选存在），或加载失败交由页面自处理。 */
const contextReady = computed(() => {
  if (store.error) return true;
  if (!store.loaded) return false;
  return (
    currentName.value === DEFAULT_APPLICATION ||
    store.applications.some((app) => app.name === currentName.value)
  );
});

/** 侧栏菜单配置见 ./application-detail-menu.ts（与路由/权限体系一致性由 module.test.ts 断言）。 */
const rootItem = applicationDetailRootItem;
const groups = applicationDetailGroups;
const visibleGroups = computed(() =>
  groups
    .map((group) => ({
      items: group.items.filter(
        (item) => !item.permission || userStore.hasPermission(item.permission)
      ),
      label: group.label,
    }))
    .filter((group) => group.items.length > 0)
);

/** 路由 :name 为权威源：先于子组件 setup 同步进 store（wsPath 依赖）。 */
watch(
  currentName,
  (name) => {
    if (name && name !== store.currentName) store.currentName = name;
  },
  { immediate: true }
);
void store.load();

/** 候选加载完成后校验：无效应用名（虚拟默认应用除外）回应用列表页。 */
watch(
  () => [store.loaded, currentName.value] as const,
  ([loaded, name]) => {
    if (!loaded) return;
    if (name === DEFAULT_APPLICATION) return;
    if (!store.applications.some((app) => app.name === name)) {
      void router.replace(`${BASE}`);
    }
  },
  { immediate: true }
);

const baseHref = computed(() => `${BASE}/${encodeURIComponent(currentName.value)}`);
function itemUrl(path: string): string {
  return `${baseHref.value}/${path}`;
}
const activeSegment = computed(() => {
  const prefix = `${baseHref.value}/`;
  return route.path.startsWith(prefix) ? route.path.slice(prefix.length).split("/")[0] : "";
});
function itemClass(path: string): string {
  const base = "flex min-w-0 items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors";
  return activeSegment.value === path
    ? `${base} bg-background font-medium text-primary`
    : `${base} text-muted-foreground hover:bg-background/60 hover:text-foreground`;
}

/** 切换应用保留当前子视图路径；子页面经 watch(application) 自行重载。 */
async function switchApplication(name: string): Promise<void> {
  if (!name || name === currentName.value) return;
  const prefix = `${BASE}/${encodeURIComponent(currentName.value)}`;
  const suffix = route.path.startsWith(prefix) ? route.path.slice(prefix.length) : "";
  await router.push(`${BASE}/${encodeURIComponent(name)}${suffix}`);
}
</script>
