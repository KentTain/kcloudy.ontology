<template>
  <OntologyPage
    class="bg-muted/60"
    description="在当前应用工作区中连接业务概念、元数据、规则与质量，建设可发布的企业语义资产。"
    :title="store.currentApplication?.displayName || application || '本体应用总览'"
  >
    <template #actions>
      <Button as-child variant="outline">
        <RouterLink :to="target('modeling')"><Boxes class="size-4" />开始建模</RouterLink>
      </Button>
      <Button as-child>
        <RouterLink :to="target('semantic')"><Sparkles class="size-4" />打开语义服务</RouterLink>
      </Button>
    </template>
    <Card class="gap-0 rounded-xl border-none py-0 shadow-none">
      <CardHeader class="gap-2 p-4">
        <div class="flex items-start gap-3">
          <div class="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <AppWindow aria-hidden="true" class="size-5" />
          </div>
          <div class="min-w-0">
            <h2 class="font-semibold">{{ store.currentApplication?.displayName || application }}</h2>
            <p class="mt-1 break-all font-mono text-xs text-muted-foreground">{{ application }}</p>
          </div>
        </div>
        <CardDescription class="whitespace-pre-line wrap-break-word leading-6">
          {{ store.currentApplication?.description || "未提供说明" }}
        </CardDescription>
      </CardHeader>
      <CardContent aria-label="应用关联配置" class="border-t px-4 py-4">
        <dl class="space-y-2.5">
          <div class="flex min-w-0 items-start gap-2" v-for="item in associations" :key="item.key">
            <dt class="flex w-28 shrink-0 items-center gap-2 pt-0.5 text-xs font-medium text-muted-foreground">
              <component aria-hidden="true" class="size-3.5" :is="item.icon" />{{ item.label }}：
            </dt>
            <dd class="min-w-0 flex-1">
              <ApplicationAssociationBadges :value="store.currentApplication?.config?.[item.key]" />
            </dd>
          </div>
        </dl>
      </CardContent>
    </Card>

    <Card aria-label="应用闭环" class="gap-0 rounded-xl border-none py-0 shadow-none">
      <CardHeader class="flex flex-row flex-wrap items-start justify-between gap-3 p-4 pb-4">
        <div class="space-y-1">
          <h2 class="font-semibold">应用闭环</h2>
        </div>
        <Badge class="max-w-full break-all whitespace-normal" variant="outline">
          {{ store.currentApplication?.displayName || application }}
        </Badge>
      </CardHeader>
      <CardContent class="px-4 pb-4">
        <ol class="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
          <li class="min-w-0 rounded-lg bg-muted/40 p-3" v-for="(stage, index) in lifecycle" :key="stage.key">
            <div class="mb-2 flex items-center justify-between">
              <span class="font-mono text-[10px] font-semibold text-muted-foreground">{{ String(index + 1).padStart(2, "0") }}</span>
              <div class="flex size-7 items-center justify-center rounded-lg" :class="stage.tone">
                <component aria-hidden="true" class="size-3.5" :is="stage.icon" />
              </div>
            </div>
            <h3 class="text-xs font-semibold">{{ stage.title }}</h3>
            <p class="mt-1 text-[11px] leading-4 text-muted-foreground">{{ stage.copy }}</p>
            <div class="mt-2 flex flex-wrap gap-1">
              <ApplicationAssociationBadges v-if="stage.configuration" :value="store.currentApplication?.config?.[stage.configuration]" />
              <Badge class="rounded-md px-1.5 text-[10px] font-normal" variant="outline" v-for="item in stage.items" :key="item">
                {{ item }}
              </Badge>
            </div>
          </li>
        </ol>
      </CardContent>
    </Card>

    <section aria-label="工作区指标">
      <h2 class="mb-3 text-sm font-semibold">工作区指标（当前已加载范围）</h2>
      <div class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatCard
          v-for="metric in metrics"
          :key="metric.key"
          :as="metric.path === 'library' ? 'div' : RouterLink"
          :label="metric.label"
          :value="metric.error ? '加载失败' : (metric.value ?? '未提供')"
          :loading="metric.loading"
          :description="metric.foot"
          :icon="metric.icon"
          :accent="metric.accent"
          :to="metric.path === 'library' ? undefined : target(metric.path)"
          :role="metric.path === 'library' ? 'button' : undefined"
          :tabindex="metric.path === 'library' ? 0 : undefined"
          @click="metric.path === 'library' ? scrollToLibrary() : undefined"
          @keydown.enter="metric.path === 'library' ? scrollToLibrary() : undefined"
        />
      </div>
    </section>

    <div class="grid items-stretch gap-4 xl:grid-cols-3">
      <Card aria-label="企业语义分层" class="min-w-0 gap-0 rounded-xl border-none py-0 shadow-none xl:col-span-2">
        <CardHeader class="flex flex-row flex-wrap items-start justify-between gap-3 p-4">
          <div class="space-y-1">
            <h2 class="font-semibold">企业语义分层</h2>
          </div>
          <Button as-child class="h-auto p-0" variant="link">
            <a href="#ontology-library-section" @click.prevent="scrollToLibrary">查看源文件<ArrowRight class="size-4" /></a>
          </Button>
        </CardHeader>
        <CardContent class="px-4 pb-4">
          <div
            class="flex flex-col gap-3 border-b border-dashed py-4 first:pt-0 last:border-b-0 last:pb-0 sm:flex-row"
            v-for="layer in layers"
            :key="layer.key"
          >
            <div
              class="flex shrink-0 items-center gap-2 rounded-lg px-4 py-3 sm:w-32 sm:flex-col sm:items-start sm:justify-center"
              :class="layer.tone"
            >
              <div class="flex items-center gap-2">
                <component aria-hidden="true" class="size-4" :is="layer.icon" />
                <h3 class="text-sm font-semibold">{{ layer.title }}</h3>
              </div>
              <span class="text-xs font-medium opacity-80">{{ layer.subtitle }}</span>
            </div>
            <div class="grid min-w-0 flex-1 gap-2 sm:grid-cols-2 2xl:grid-cols-3">
              <div class="min-w-0 rounded-lg border bg-muted/20 px-3 py-3" v-for="item in layer.items" :key="item.title">
                <h4 class="text-sm font-medium">{{ item.title }}</h4>
                <p class="mt-1 text-xs leading-5 text-muted-foreground">{{ item.copy }}</p>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      <div class="min-w-0 space-y-4">
        <Card aria-label="快速开始" class="gap-0 rounded-xl border-none py-0 shadow-none">
          <CardHeader class="gap-1 p-4 pb-4">
            <h2 class="font-semibold">快速开始</h2>
            <CardDescription>按照从模型到服务的顺序，建立第一条语义链路。</CardDescription>
          </CardHeader>
          <CardContent class="px-4 pb-4">
            <div class="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-2 2xl:grid-cols-3">
              <RouterLink
                class="min-w-0 rounded-lg border bg-muted/10 p-3 transition hover:border-primary/40 hover:bg-primary/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                v-for="(item, index) in quickStart"
                :key="item.path"
                :to="target(item.path)"
              >
                <h3 class="text-sm font-semibold">{{ String(index + 1).padStart(2, "0") }} · {{ item.label }}</h3>
                <p class="mt-2 text-xs leading-5 text-muted-foreground">{{ item.copy }}</p>
              </RouterLink>
            </div>
          </CardContent>
        </Card>
        <Card aria-label="最近任务" class="gap-0 rounded-xl border-none py-0 shadow-none">
          <CardHeader class="flex flex-row items-start justify-between gap-3 p-4 pb-4">
            <div class="space-y-1">
              <h2 class="font-semibold">最近任务</h2>
              <CardDescription>完整状态可在任务中心查看（批 E 开放）。</CardDescription>
            </div>
            <Button as-child class="h-auto shrink-0 p-0" variant="link">
              <RouterLink :to="target('jobs')">全部任务<ArrowRight class="size-3.5" /></RouterLink>
            </Button>
          </CardHeader>
          <CardContent class="px-4 pb-4">
            <div class="flex flex-col items-center gap-2 rounded-lg bg-muted/30 px-4 py-6 text-center">
              <Clock3 aria-hidden="true" class="size-7 text-muted-foreground" />
              <p class="text-sm font-medium">异步任务中心即将开放</p>
              <p class="text-xs leading-5 text-muted-foreground">推理、实例生成与发布任务将在这里追踪执行轨迹。</p>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>

    <!-- 审查处置：本体库区块随原 library 叶权限码过滤（ontology:artifact:read） -->
    <section
      id="ontology-library-section"
      aria-label="本体库"
      class="scroll-mt-2"
      v-if="canViewLibrary"
    >
      <div class="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div class="min-w-0">
          <h2 class="text-sm font-semibold">本体库</h2>
          <p class="mt-1 text-xs text-muted-foreground">管理当前应用的本体源文件，并浏览其他应用已发布的共享本体。</p>
        </div>
        <Tabs v-model="libraryTab">
          <TabsList aria-label="本体库分区">
            <TabsTrigger value="files"><FileCode2 class="size-4" />应用源文件</TabsTrigger>
            <TabsTrigger value="shared"><LibraryIcon class="size-4" />已发布本体</TabsTrigger>
          </TabsList>
        </Tabs>
      </div>
      <div class="flex h-105 min-h-0 flex-col overflow-hidden rounded-xl border bg-card p-4">
        <OntologyFilesPanel v-if="libraryTab === 'files'" class="min-h-0 flex-1" />
        <SharedLibraryPanel v-else-if="libraryTab === 'shared'" class="min-h-0 flex-1" />
      </div>
    </section>
  </OntologyPage>
</template>
<script lang="ts" setup>
import {
  AppWindow,
  ArrowRight,
  BookOpen,
  Boxes,
  Clock3,
  Database,
  FileCode2,
  GitBranch,
  Layers3,
  LibraryIcon,
  Network,
  ShieldCheck,
  Sparkles,
  Upload,
  Workflow,
} from "lucide-vue-next";
import { type Component, computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { Badge, Button, StatCard, type StatCardAccent, Tabs, TabsList, TabsTrigger } from "@/components";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { useUserStore } from "@/framework/stores";
import type { ApplicationGraphResponse } from "@/ontology/api/governance/workspaceApplications";
import { getApplicationGraph } from "@/ontology/api/governance/workspaceApplications";
import { listWorkspaceArtifacts } from "@/ontology/api/governance/workspaceArtifacts";
import { listWorkspaceReleases } from "@/ontology/api/governance/workspaceReleases";
import { listWorkspaceRules } from "@/ontology/api/governance/workspaceRules";
import OntologyFilesPanel from "@/ontology/components/om/governance/ontology/OntologyFilesPanel.vue";
import ApplicationAssociationBadges from "@/ontology/components/ontology-console/applications/ApplicationAssociationBadges.vue";
import SharedLibraryPanel from "@/ontology/components/ontology-console/library/SharedLibraryPanel.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";
import { useOntologyWorkspace } from "@/ontology/components/ontology-console/use-ontology-workspace";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";

defineOptions({ name: "OntologyApplicationDetailPage" });
const { store, application } = useOntologyWorkspace();
const userStore = useUserStore();
// 本体库区块随原 library 叶权限码过滤（审查处置：ontology:artifact:read）
const canViewLibrary = computed(() => userStore.hasPermission("ontology:artifact:read"));
// 本体库区块（批 A4：library 页并入总览）：应用源文件 / 已发布本体切换
const libraryTab = ref("files");
/** 锚定滚动：框架 scrollBehavior 恒回顶部，需手动定位区块。 */
function scrollToLibrary(): void {
  document.getElementById("ontology-library-section")?.scrollIntoView({ behavior: "smooth" });
}
// 应用总览面包屑随当前应用名称响应更新。
useAppBreadcrumbs(() => [
  { label: "本体应用", to: "/ontology/console/applications" },
  { label: store.currentApplication?.displayName || application.value || "应用总览" },
]);
const blue = "bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-400";
const green = "bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-400";
const amber = "bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-400";
const purple = "bg-violet-50 text-violet-600 dark:bg-violet-500/10 dark:text-violet-400";

/** 六指标：类/属性/实例取图投影 stats，源文件/规则/发布取列表长度。 */
const modelGraph = useGraphStats("model");
const dataGraph = useGraphStats("data");
const artifacts = useListCount(listWorkspaceArtifacts);
const rules = useListCount(() => listWorkspaceRules());
const releases = useListCount(() => listWorkspaceReleases(100));

function useGraphStats(mode: "model" | "data") {
  const loading = ref(false);
  const error = ref("");
  const stats = ref<Record<string, number>>({});
  async function load(): Promise<void> {
    if (!application.value) return;
    loading.value = true;
    error.value = "";
    try {
      const response: ApplicationGraphResponse = await getApplicationGraph(application.value, {
        mode,
      });
      stats.value = response.graph.stats;
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : String(cause);
    } finally {
      loading.value = false;
    }
  }
  watch(application, load, { immediate: true });
  return { loading, error, stats };
}

function useListCount(fetcher: () => Promise<unknown[]>) {
  const loading = ref(false);
  const error = ref("");
  const count = ref<number | undefined>();
  async function load(): Promise<void> {
    if (!application.value) return;
    loading.value = true;
    error.value = "";
    try {
      const rows = await fetcher();
      count.value = Array.isArray(rows) ? rows.length : undefined;
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : String(cause);
    } finally {
      loading.value = false;
    }
  }
  watch(application, load, { immediate: true });
  return { loading, error, count };
}

const metrics = computed<
  {
    accent: StatCardAccent;
    error: string;
    foot: string;
    icon: Component;
    key: string;
    label: string;
    loading: boolean;
    path: string;
    value?: number;
  }[]
>(() => [
  {
    key: "classes",
    label: "工作区类",
    foot: "可复用语义类型",
    icon: Boxes,
    path: "modeling",
    accent: "blue",
    loading: modelGraph.loading.value,
    error: modelGraph.error.value,
    value: modelGraph.stats.value.classes,
  },
  {
    key: "properties",
    label: "属性与关系",
    foot: "域 / 范围 / 基数",
    icon: GitBranch,
    path: "modeling",
    accent: "green",
    loading: modelGraph.loading.value,
    error: modelGraph.error.value,
    value: modelGraph.stats.value.properties,
  },
  {
    key: "artifacts",
    label: "本体源文件",
    foot: "当前工作区源文件",
    icon: FileCode2,
    path: "library",
    accent: "orange",
    loading: artifacts.loading.value,
    error: artifacts.error.value,
    value: artifacts.count.value,
  },
  {
    key: "individuals",
    label: "实例",
    foot: "应用工作区实例",
    icon: Network,
    path: "individuals",
    accent: "purple",
    loading: dataGraph.loading.value,
    error: dataGraph.error.value,
    value: dataGraph.stats.value.individuals,
  },
  {
    key: "rules",
    label: "规则",
    foot: "试运行与推理执行",
    icon: Workflow,
    path: "rules",
    accent: "teal",
    loading: rules.loading.value,
    error: rules.error.value,
    value: rules.count.value,
  },
  {
    key: "releases",
    label: "发布版本",
    foot: "快照、审批与回滚",
    icon: Upload,
    path: "releases",
    accent: "pink",
    loading: releases.loading.value,
    error: releases.error.value,
    value: releases.count.value,
  },
]);

const associations: {
  icon: typeof Layers3;
  key: "productDomains" | "metadataSources" | "linkedGlossaries";
  label: string;
}[] = [
  { icon: Layers3, key: "productDomains", label: "业务域" },
  { icon: Database, key: "metadataSources", label: "关联数据库" },
  { icon: BookOpen, key: "linkedGlossaries", label: "关联术语库" },
];
/** 生命周期的动态标签来自实际配置，静态标签仅描述平台能力。 */
interface LifecycleStage {
  configuration?: "productDomains" | "metadataSources" | "linkedGlossaries";
  copy: string;
  icon: Component;
  items?: string[];
  key: string;
  title: string;
  tone: string;
}
const lifecycle: LifecycleStage[] = [
  {
    configuration: "metadataSources",
    copy: "从表、字段、事件和血缘开始",
    icon: Database,
    key: "metadata",
    title: "元数据资产",
    tone: blue,
  },
  {
    copy: "采集、标准化并绑定语义属性",
    icon: GitBranch,
    items: ["连接器采集", "字段映射", "推荐与审核"],
    key: "ingestion",
    title: "接入与映射",
    tone: purple,
  },
  {
    configuration: "productDomains",
    copy: "按业务产品组织可复用数据能力",
    icon: ShieldCheck,
    key: "governance",
    title: "数据治理",
    tone: green,
  },
  {
    configuration: "productDomains",
    copy: "按业务产品组织可复用数据能力",
    icon: Layers3,
    key: "product",
    title: "产品域",
    tone: amber,
  },
  {
    copy: "类、属性、实例、规则和版本发布",
    icon: Boxes,
    items: ["模型设计", "推理校验", "版本发布"],
    key: "ontology",
    title: "应用本体",
    tone: blue,
  },
  {
    copy: "把受控语义能力交给 Agent 使用",
    icon: Sparkles,
    key: "agent",
    title: "MCP 智能体",
    tone: purple,
  },
];
const layers = [
  {
    icon: BookOpen,
    items: [
      { copy: "资产、血缘、质量和治理语义", title: "元数据底座词汇" },
      { copy: "统一 URI 与域范围", title: "类与属性" },
      { copy: "术语与受控词表", title: "SKOS 概念" },
    ],
    key: "shared",
    subtitle: "Shared",
    title: "共享核心",
    tone: blue,
  },
  {
    icon: Layers3,
    items: [
      { copy: "客户、产品、组织、资源", title: "业务领域本体" },
      { copy: "把数据字段变成语义事实", title: "映射与规则" },
    ],
    key: "domain",
    subtitle: "Domain",
    title: "领域模型",
    tone: amber,
  },
  {
    icon: Network,
    items: [
      { copy: "应用级 named graph", title: "Individual" },
      { copy: "SHACL、OWL、证据链", title: "推理与质量" },
      { copy: "审批后进入生产图", title: "版本发布" },
    ],
    key: "application",
    subtitle: "Application",
    title: "应用实例",
    tone: green,
  },
];
const quickStart = [
  { copy: "定义类与属性，明确域、范围及继承关系。", label: "建立词汇", path: "modeling" },
  { copy: "创建字段映射，审核推荐候选后批量实例化。", label: "接入数据", path: "mappings" },
  { copy: "运行 SHACL 与 OWL 检查，核验发布条件。", label: "质量门禁", path: "quality" },
  { copy: "试运行规则，确认结果后激活和执行。", label: "添加推理", path: "rules" },
  { copy: "生成快照，经审批后发布到生产图。", label: "发布版本", path: "releases" },
  { copy: "通过语义查询、关系路径和证据消费本体能力。", label: "提供服务", path: "semantic" },
];
/** 所有入口显式携带稳定应用名（详情布局改造批 A3：:name 参数化路径）。 */
function target(path: string): string {
  return `/ontology/console/applications/${encodeURIComponent(application.value)}/${path}`;
}
</script>
