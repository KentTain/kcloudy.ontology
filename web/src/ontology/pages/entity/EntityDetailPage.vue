<script setup lang="ts">
/**
 * 通用实体详情模板页（配置驱动，双轨期与专属详情页并存）：
 * 按 EntityDetailTabRegistry 装配 tab 集（概览/标签/术语/数据面扩展/血缘/版本）。
 * 数据面扩展 tab 组件 defineAsyncComponent 懒加载、按实体类型启用。
 * 实体不存在或跨租户时统一空态，不泄露数据存在性。
 */

import { ArrowLeft, GitBranch, ThumbsDown, ThumbsUp } from "@lucide/vue";
import { computed, defineAsyncComponent, onMounted, ref } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { Badge, Button, type DescriptionItem, DescriptionList, Loading } from "@/components";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { preview_library_file } from "@/document/api/library/document";
import { useUserStore } from "@/framework/stores";
import { getErrorMessage, notifyError } from "@/framework/utils/feedback";
import {
  addFollower,
  listFollowers,
  removeFollower,
  voteEntity,
} from "@/ontology/api/catalog/social";
import { buildEntityLink } from "@/ontology/api/collaboration/tasks";
import {
  getEntityByName,
  listEntityVersions,
  type OmEntityDetail,
  type OmEntityVersion,
} from "@/ontology/api/shared/entityEngine";
import AnnouncementBanner from "@/ontology/components/collaboration/AnnouncementBanner.vue";
import AnnouncementFormDialog from "@/ontology/components/collaboration/AnnouncementFormDialog.vue";
import RequestTaskDialog from "@/ontology/components/collaboration/RequestTaskDialog.vue";
import InlineEdit from "@/ontology/components/common/InlineEdit.vue";
import GlossaryTermDetailPanel from "@/ontology/components/governance/GlossaryTermDetailPanel.vue";
import {
  getEntityDetailConfig,
  getTabsForEntityType,
} from "@/ontology/config/entityDetailRegistry";
import type { GlossaryTerm } from "@/ontology/types";

const EntitySampleDataTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntitySampleDataTab.vue")
);
const EntityProfilerTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityProfilerTab.vue")
);
const EntityQueriesTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityQueriesTab.vue")
);
const EntityJoinsTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityJoinsTab.vue")
);
const EntityCustomMetricTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityCustomMetricTab.vue")
);
const EntityContractTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityContractTab.vue")
);
const EntitySuiteCasesTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntitySuiteCasesTab.vue")
);
const EntitySuiteExecutionsTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntitySuiteExecutionsTab.vue")
);
const EntityActivityFeedTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityActivityFeedTab.vue")
);
const EntityCustomPropertiesTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityCustomPropertiesTab.vue")
);
const EntityObservabilityTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityObservabilityTab.vue")
);
const EntityConnectionTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityConnectionTab.vue")
);
const EntityAssetsTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityAssetsTab.vue")
);
const EntityIngestionTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityIngestionTab.vue")
);
const EntityInsightsTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityInsightsTab.vue")
);
const EntityColumnsTab = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityColumnsTab.vue")
);
const EntityVersionsTimeline = defineAsyncComponent(
  () => import("@/ontology/components/detail/EntityVersionsTimeline.vue")
);
const TermsPanel = defineAsyncComponent(
  () => import("@/ontology/components/detail/TermsPanel.vue")
);

const route = useRoute();
const router = useRouter();

const entityType = computed(() => String(route.params.entityType ?? ""));
const fqn = computed(() => String(route.params.fqn ?? ""));
const config = computed(() => getEntityDetailConfig(entityType.value));

const userStore = useUserStore();
/** tab 集按实体类型 + tab 级权限码双重过滤（C8：contract 挂 ontology:datacontract:read） */
const visibleTabs = computed(() =>
  getTabsForEntityType(entityType.value).filter(
    (tab) => !tab.permission || userStore.hasPermission(tab.permission)
  )
);

function isTabVisible(key: string): boolean {
  return visibleTabs.value.some((tab) => tab.key === key);
}

const entity = ref<OmEntityDetail | null>(null);
const versions = ref<OmEntityVersion[]>([]);
const loading = ref(false);
const missing = ref(false);
/** 写权限（读权限码同资源 :write 推导；无写权限不渲染行内编辑/编辑入口） */
const canEdit = computed(() => {
  const readPermission = config.value?.readPermission;
  if (!readPermission) return false;
  return userStore.hasPermission(readPermission.replace(/:read$/, ":write"));
});

// ========== 协作任务（C10-B1 5.4）：发起请求（门控 ontology:task:write） ==========
const canRequestTask = computed(() => userStore.hasPermission("ontology:task:write"));
const taskRequestOpen = ref(false);

// ========== 公告横幅（C10 余项 B1 尾巴）：active 横幅 + 发布（同 task:write 门） ==========
const announceOpen = ref(false);
const announcementRefreshKey = ref(0);

/** 概览展示排除的字段（描述/责任人/标签改行内编辑；术语/血缘在独立 tab） */
const OVERVIEW_EXCLUDED = new Set([
  "tags",
  "terms",
  "owner",
  "documentFileId",
  "documentLibraryId",
  "documentFolderPath",
]);

// 重关联字段请求展开（E2E 2026-09-30：概览标签/责任人此前被 HEAVY_FIELDS 裁剪）
const DETAIL_FIELDS = "owner,tags,followers,experts,reviewers,extension,usageSummary,profile";

// ========== P3-B Drive 族源文件引用：document 源三键走保留键显式回读 ==========
const DRIVE_SOURCE_TYPES = new Set(["file", "directory", "spreadsheet", "worksheet"]);
const detailFields = computed(() => {
  if (!DRIVE_SOURCE_TYPES.has(entityType.value)) return DETAIL_FIELDS;
  return `${DETAIL_FIELDS},documentFileId,documentLibraryId,documentFolderPath`;
});
const sourceDocumentId = computed(() => {
  const raw = entity.value?.documentFileId;
  return typeof raw === "string" && raw ? raw : "";
});
const openingSource = ref(false);

/** 经 document 预览链路打开源文件（302 预签名流 → blob 新窗口，失败 toast） */
async function openSourceFile() {
  if (!sourceDocumentId.value || openingSource.value) return;
  openingSource.value = true;
  try {
    const blob = (await preview_library_file(
      { document_id: sourceDocumentId.value },
      { responseType: "blob" }
    )) as Blob;
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank", "noopener");
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (error) {
    notifyError(getErrorMessage(error, "源文件打开失败（可能已被文档库删除）"));
  } finally {
    openingSource.value = false;
  }
}

async function loadEntity() {
  if (!config.value) {
    missing.value = true;
    return;
  }
  loading.value = true;
  try {
    entity.value = await getEntityByName(config.value.collection, fqn.value, detailFields.value);
  } catch {
    // 404 / 403 / 跨租户统一空态，不区分原因
    missing.value = true;
  } finally {
    loading.value = false;
  }
}

async function loadVersions() {
  if (!config.value || !entity.value) return;
  try {
    versions.value = await listEntityVersions(config.value.collection, entity.value.id);
  } catch (error) {
    notifyError(getErrorMessage(error, "版本列表加载失败"));
  }
}

onMounted(async () => {
  await loadEntity();
  await loadVersions();
  void loadFollowState();
});

function goBack() {
  router.back();
}

const overviewItems = computed<DescriptionItem[]>(() => {
  const detail = entity.value;
  if (!detail) return [];
  const items: DescriptionItem[] = [
    { label: "名称", value: detail.name },
    { label: "显示名", value: detail.displayName || "-" },
    { label: "版本", value: String(detail.version) },
  ];
  // 类型化 payload 字段（标量直接渲染，对象/数组 JSON 序列化摘要）
  for (const [key, value] of Object.entries(detail)) {
    if (OVERVIEW_EXCLUDED.has(key)) continue;
    if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
      if (
        [
          "name",
          "fullyQualifiedName",
          "displayName",
          "description",
          "version",
          "id",
          "deleted",
        ].includes(key)
      )
        continue;
      items.push({ label: key, value: String(value) });
    }
  }
  items.push({ label: "全限定名", value: detail.fullyQualifiedName });
  return items;
});

const tags = computed(() => entity.value?.tags ?? []);

// ========== 社交能力（C9 A3）：关注 + 投票 ==========
/** 实体 payload.votes（后端冗余聚合：upVotes/downVotes/voters[{id, direction}]） */
const votes = computed<{
  upVotes: number;
  downVotes: number;
  voters: { id: string; direction?: string }[];
}>(
  () =>
    (entity.value?.votes as {
      upVotes: number;
      downVotes: number;
      voters: { id: string; direction?: string }[];
    }) ?? { upVotes: 0, downVotes: 0, voters: [] }
);
const isFollowing = ref(false);
const socialBusy = ref(false);

async function loadFollowState() {
  if (!config.value || !entity.value) return;
  const userId = userStore.userInfo?.id;
  if (!userId) return;
  try {
    const followers = await listFollowers(config.value.collection, entity.value.id);
    isFollowing.value = followers.some((follower) => follower.id === userId);
  } catch {
    isFollowing.value = false;
  }
}

async function toggleFollow() {
  if (!config.value || !entity.value || socialBusy.value) return;
  const userId = userStore.userInfo?.id;
  if (!userId) return;
  socialBusy.value = true;
  try {
    if (isFollowing.value) {
      await removeFollower(config.value.collection, entity.value.id, userId);
      isFollowing.value = false;
    } else {
      await addFollower(config.value.collection, entity.value.id, userId);
      isFollowing.value = true;
    }
  } catch (error) {
    notifyError(getErrorMessage(error, "关注状态更新失败"));
  } finally {
    socialBusy.value = false;
  }
}

/** 投票：同向再点取消（unVoted），异向改投 */
async function vote(direction: "up" | "down") {
  if (!config.value || !entity.value || socialBusy.value) return;
  const current = votes.value.voters.find((voter) => voter.id === userStore.userInfo?.id);
  const next = current?.direction === direction ? "unVoted" : direction;
  socialBusy.value = true;
  try {
    await voteEntity(config.value.collection, entity.value.id, next as "up" | "down" | "unVoted");
    await loadEntity();
  } catch (error) {
    notifyError(getErrorMessage(error, "投票失败"));
  } finally {
    socialBusy.value = false;
  }
}

const versionRows = computed(() => [...versions.value].sort((a, b) => b.version - a.version));

const tableColumns = computed(
  () => (entity.value?.columns as { name: string }[] | undefined) ?? []
);
</script>

<template>
  <div class="flex h-full min-h-0 flex-col gap-4 overflow-auto p-4">
    <!-- FQN 面包屑 -->
    <div class="flex flex-wrap items-center gap-1 text-sm text-muted-foreground" data-testid="fqn-breadcrumb">
      <template v-for="(segment, index) in fqn.split('.')" :key="index">
        <span v-if="index > 0">.</span>
        <span :class="index === fqn.split('.').length - 1 ? 'font-medium text-foreground' : ''">
          {{ segment }}
        </span>
      </template>
    </div>

    <div v-if="loading" data-testid="entity-loading">
      <Loading />
    </div>

    <!-- 空态：不存在 / 跨租户 / 未注册类型，统一不泄露 -->
    <div
      v-else-if="missing || !entity"
      class="flex flex-1 flex-col items-center justify-center gap-3 rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm py-16"
      data-testid="entity-missing"
    >
      <p class="text-sm text-muted-foreground">实体不存在或暂无访问权限</p>
      <Button variant="outline" size="sm" @click="goBack">
        <ArrowLeft class="mr-1 h-4 w-4" /> 返回
      </Button>
    </div>

    <template v-else>
      <!-- 公告横幅（C10 余项 B1 尾巴）：active 时间窗内展示 -->
      <AnnouncementBanner
        :entity-link="buildEntityLink(entityType, fqn)"
        :refresh-key="announcementRefreshKey"
      />
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 class="text-xl font-semibold" data-testid="page-title">
            {{ entity.displayName || entity.name }}
          </h2>
          <div class="mt-2 flex flex-wrap items-center gap-1">
            <Badge variant="outline" class="h-6 px-2 leading-5 rounded-lg">
              {{ config?.label ?? entityType }}
            </Badge>
            <Badge v-for="tag in tags" :key="tag.tagFQN" variant="secondary" class="h-6 px-2 leading-5 rounded-lg">
              {{ tag.tagFQN }}
            </Badge>
          </div>
        </div>
        <div v-if="canEdit || canRequestTask" class="flex shrink-0 items-center gap-1" data-testid="entity-social">
          <Button
            v-if="canRequestTask"
            variant="outline"
            size="sm"
            data-testid="request-task-button"
            @click="taskRequestOpen = true"
          >
            发起请求
          </Button>
          <Button
            v-if="canRequestTask"
            variant="outline"
            size="sm"
            data-testid="announce-button"
            @click="announceOpen = true"
          >
            发布公告
          </Button>
          <Button
            v-if="sourceDocumentId"
            variant="outline"
            size="sm"
            data-testid="open-source-file-button"
            :disabled="openingSource"
            @click="openSourceFile"
          >
            查看源文件
          </Button>
          <template v-if="canEdit">
          <Button
            variant="outline"
            size="sm"
            :disabled="socialBusy"
            :data-testid="isFollowing ? 'unfollow-button' : 'follow-button'"
            @click="toggleFollow"
          >
            {{ isFollowing ? "取消关注" : "关注" }}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            :disabled="socialBusy"
            data-testid="vote-up-button"
            @click="vote('up')"
          >
            <ThumbsUp class="mr-1 h-4 w-4" /> {{ votes.upVotes }}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            :disabled="socialBusy"
            data-testid="vote-down-button"
            @click="vote('down')"
          >
            <ThumbsDown class="mr-1 h-4 w-4" /> {{ votes.downVotes }}
          </Button>
          </template>
        </div>
      </div>

      <Tabs default-value="overview" class="flex min-h-[360px] flex-1 flex-col">
        <TabsList class="shrink-0 flex-wrap">
          <TabsTrigger v-for="tab in visibleTabs" :key="tab.key" :value="tab.key">
            {{ tab.label }}
          </TabsTrigger>
        </TabsList>

        <!-- 概览：行内编辑（描述/责任人/标签）+ 核心列与类型化 payload 字段 -->
        <TabsContent value="overview" class="flex-1">
          <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
            <div class="border-b px-5 py-3 text-sm font-medium">基础信息</div>
            <div class="space-y-4 px-5 py-4" data-testid="entity-overview">
              <div class="flex items-start gap-4">
                <span class="w-20 shrink-0 pt-0.5 text-sm text-muted-foreground">描述</span>
                <InlineEdit
                  class="flex-1"
                  field="description"
                  :collection="config!.collection"
                  :fqn="fqn"
                  :value="entity.description"
                  :can-edit="canEdit"
                  @saved="loadEntity"
                />
              </div>
              <div class="flex items-start gap-4">
                <span class="w-20 shrink-0 pt-0.5 text-sm text-muted-foreground">责任人</span>
                <InlineEdit
                  class="flex-1"
                  field="owner"
                  :collection="config!.collection"
                  :fqn="fqn"
                  :value="entity.owner"
                  :can-edit="canEdit"
                  @saved="loadEntity"
                />
              </div>
              <div class="flex items-start gap-4">
                <span class="w-20 shrink-0 pt-0.5 text-sm text-muted-foreground">标签</span>
                <InlineEdit
                  class="flex-1"
                  field="tags"
                  :collection="config!.collection"
                  :fqn="fqn"
                  :value="entity.tags"
                  :can-edit="canEdit"
                  @saved="loadEntity"
                />
              </div>
              <!-- 术语细节字段（C10 余项 B5）：synonyms/reviewers/references 分区 + 编辑弹窗 -->
              <GlossaryTermDetailPanel
                v-if="entityType === 'glossaryTerm' && entity"
                :term="(entity as unknown as GlossaryTerm)"
                :can-edit="canEdit"
                @saved="loadEntity"
              />
              <DescriptionList :items="overviewItems" />
            </div>
          </div>
        </TabsContent>

        <!-- 标签 -->
        <TabsContent value="tags" class="flex-1">
          <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
            <div class="border-b px-5 py-3 text-sm font-medium">标签</div>
            <div class="flex flex-wrap gap-2 px-5 py-4" data-testid="entity-tags">
              <Badge v-for="tag in tags" :key="tag.tagFQN" variant="outline">{{ tag.tagFQN }}</Badge>
              <span v-if="!tags.length" class="text-sm text-muted-foreground">暂无标签</span>
            </div>
          </div>
        </TabsContent>

        <!-- 术语：已绑术语 + 语义推荐闭环（C14 D1，接受/解绑走 upsert 后刷新实体） -->
        <TabsContent v-if="isTabVisible('terms')" value="terms" class="flex-1">
          <TermsPanel
            v-if="entity && config"
            :entity-type="entityType"
            :entity-id="entity.id"
            :collection="config.collection"
            :entity="entity"
            :can-edit="canEdit"
            @refreshed="loadEntity"
          />
        </TabsContent>

        <!-- 列定义：table 专属（payload 内嵌 columns） -->
        <TabsContent v-if="isTabVisible('columns')" value="columns" class="flex-1">
          <EntityColumnsTab
            v-if="entity"
            :columns="tableColumns"
            :collection="config!.collection"
            :table-id="entity.id"
            @refreshed="loadEntity"
          />
        </TabsContent>

        <!-- 数据面扩展 tab：懒加载组件，按实体类型启用 -->        <TabsContent v-if="isTabVisible('sampleData')" value="sampleData" class="flex-1">
          <EntitySampleDataTab
            v-if="entity"
            :collection="config!.collection"
            :entity-type="entityType"
            :entity="entity"
          />
        </TabsContent>

        <TabsContent v-if="isTabVisible('profiler')" value="profiler" class="flex-1">
          <EntityProfilerTab
            v-if="entity"
            :collection="config!.collection"
            :entity-type="entityType"
            :entity="entity"
          />
        </TabsContent>

        <TabsContent v-if="isTabVisible('queries')" value="queries" class="flex-1">
          <EntityQueriesTab
            v-if="entity"
            :collection="config!.collection"
            :entity-type="entityType"
            :entity="entity"
          />
        </TabsContent>

        <TabsContent v-if="isTabVisible('joins')" value="joins" class="flex-1">
          <EntityJoinsTab
            v-if="entity"
            :collection="config!.collection"
            :entity-type="entityType"
            :entity="entity"
            @refresh="loadEntity"
          />
        </TabsContent>

        <TabsContent v-if="isTabVisible('customMetric')" value="customMetric" class="flex-1">
          <EntityCustomMetricTab
            v-if="entity"
            :collection="config!.collection"
            :entity-type="entityType"
            :entity="entity"
            @refresh="loadEntity"
          />
        </TabsContent>

        <TabsContent v-if="isTabVisible('contract')" value="contract" class="flex-1">
          <EntityContractTab
            v-if="entity"
            :entity-type="entityType"
            :fqn="fqn"
            :entity="entity"
            @refresh="loadEntity"
          />
        </TabsContent>

        <TabsContent v-if="isTabVisible('testCases')" value="testCases" class="flex-1">
          <EntitySuiteCasesTab v-if="entity" :entity-type="entityType" :fqn="fqn" :entity="entity" />
        </TabsContent>

        <TabsContent v-if="isTabVisible('suiteExecutions')" value="suiteExecutions" class="flex-1">
          <EntitySuiteExecutionsTab v-if="entity" :entity-type="entityType" :fqn="fqn" :entity="entity" />
        </TabsContent>

        <TabsContent v-if="isTabVisible('activityFeed')" value="activityFeed" class="flex-1">
          <EntityActivityFeedTab
            v-if="entity"
            :collection="config!.collection"
            :entity-type="entityType"
            :entity="entity"
          />
        </TabsContent>

        <!-- 横切 tab：自定义属性 / 可观测性 -->
        <TabsContent v-if="isTabVisible('customProperties')" value="customProperties" class="flex-1">
          <EntityCustomPropertiesTab
            v-if="entity"
            :collection="config!.collection"
            :fqn="fqn"
            :entity="entity"
            :can-edit="canEdit"
            :entity-type="entityType"
            @refreshed="loadEntity"
          />
        </TabsContent>

        <TabsContent v-if="isTabVisible('observability')" value="observability" class="flex-1">
          <EntityObservabilityTab v-if="entity" :entity-type="entityType" :fqn="fqn" :entity="entity" />
        </TabsContent>

        <!-- 服务详情系：连接配置 / 资产 / 摄取管线 / 洞察 -->
        <TabsContent v-if="isTabVisible('connection')" value="connection" class="flex-1">
          <EntityConnectionTab
            v-if="entity"
            :collection="config!.collection"
            :fqn="fqn"
            :entity="entity"
            :can-edit="canEdit"
            @refreshed="loadEntity"
          />
        </TabsContent>

        <TabsContent v-if="isTabVisible('assets')" value="assets" class="flex-1">
          <EntityAssetsTab v-if="entity" :entity-type="entityType" :fqn="fqn" :entity="entity" />
        </TabsContent>

        <TabsContent v-if="isTabVisible('ingestion')" value="ingestion" class="flex-1">
          <EntityIngestionTab v-if="entity" :entity-type="entityType" :fqn="fqn" :entity="entity" />
        </TabsContent>

        <TabsContent v-if="isTabVisible('insights')" value="insights" class="flex-1">
          <EntityInsightsTab v-if="entity" :entity-type="entityType" :fqn="fqn" :entity="entity" />
        </TabsContent>

        <!-- 血缘：跳转血缘图谱页 -->
        <TabsContent value="lineage" class="flex-1">
          <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
            <div class="border-b px-5 py-3 text-sm font-medium">血缘</div>
            <div class="flex items-center gap-3 px-5 py-4" data-testid="entity-lineage">
              <GitBranch class="h-4 w-4 text-muted-foreground" />
              <span class="text-sm text-muted-foreground">在血缘图谱中查看该资产的上游与下游</span>
              <RouterLink to="/ontology/lineage">
                <Button variant="outline" size="sm">打开血缘图谱</Button>
              </RouterLink>
            </div>
          </div>
        </TabsContent>

        <!-- 版本入口：时间线（C2 4.3）+ 对比页路由 -->
        <TabsContent value="versions" class="flex-1">
          <EntityVersionsTimeline
            :versions="versionRows"
            :entity-type="entityType"
            :fqn="fqn"
          />
        </TabsContent>
      </Tabs>

      <!-- 发起协作任务（C10-B1） -->
      <RequestTaskDialog
        :open="taskRequestOpen"
        :entity-type="entityType"
        :entity-fqn="fqn"
        @update:open="(value: boolean) => (taskRequestOpen = value)"
      />
      <!-- 发布公告（C10 余项 B1 尾巴） -->
      <AnnouncementFormDialog
        :open="announceOpen"
        :entity-type="entityType"
        :entity-fqn="fqn"
        @update:open="(value: boolean) => (announceOpen = value)"
        @created="announcementRefreshKey++"
      />
    </template>
  </div>
</template>
