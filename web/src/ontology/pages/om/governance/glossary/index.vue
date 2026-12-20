<template>
  <main class="relative flex h-full min-h-0 flex-col overflow-hidden bg-muted/60">
    <header class="flex shrink-0 flex-wrap items-start justify-between gap-3 px-4 pt-4">
      <div class="min-w-0 space-y-1">
        <h1 class="truncate text-xl font-semibold tracking-normal">业务术语</h1>
        <p class="max-w-3xl text-sm text-muted-foreground">
          管理业务术语与术语，定义业务语义基准；关系类型约束术语间的语义关系。
        </p>
      </div>

      <DropdownMenu v-if="canImport">
        <DropdownMenuTrigger asChild>
          <Button data-testid="glossary-import-button" size="sm" type="button">
            <UploadIcon class="size-4" />
            导入
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="w-auto min-w-40">
          <DropdownMenuItem data-testid="glossary-import-pack" @click="packOpen = true">
            <PackageIcon class="size-4" />
            本体包导入
          </DropdownMenuItem>
          <DropdownMenuSub>
            <DropdownMenuSubTrigger data-testid="glossary-import-csv">
              <FileSpreadsheetIcon class="size-4" />
              CSV 实体导入
            </DropdownMenuSubTrigger>
            <DropdownMenuSubContent class="max-h-72 overflow-y-auto">
              <DropdownMenuItem
                v-for="option in csvOptions"
                :key="option.entityType"
                :data-testid="`glossary-import-csv-${option.entityType}`"
                @click="openCsvImport(option.entityType)"
              >
                {{ option.label }}
              </DropdownMenuItem>
            </DropdownMenuSubContent>
          </DropdownMenuSub>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>

    <div class="min-h-0 flex-1 px-4 pb-4">
      <div class="flex h-full min-h-0 overflow-hidden">
        <AnimatePresence>
          <Motion
            as="div"
            class="h-full overflow-hidden"
            exit="closed"
            :animate="sideBarOpen ? 'open' : 'closed'"
            :initial="false"
            :variants="{ closed: { width: 0 }, open: { width: 316 } }">
            <div class="flex h-full w-79 min-w-79">
              <GlossaryTreeNav
                ref="treeNavRef"
                :error="listError"
                :glossaries="glossaries"
                :loading="listLoading"
                :selected-glossary-fqn="treeSelectedGlossaryFqn"
                :selected-term-fqn="selectedTermFqn"
                :show-relations="canViewRelations"
                @add="openCreateGlossary"
                @delete="confirmDeleteGlossary"
                @edit="openEditGlossary"
                @relations="relationsOpen = true"
                @retry="loadGlossaries({ preferredFqn: treeSelectedGlossaryFqn, selectFirst: true })"
                @select-glossary="handleGlossarySelect"
                @select-term="handleTermSelect" />
              <div class="w-4"></div>
            </div>
          </Motion>
        </AnimatePresence>

        <GlossaryDetails
          v-if="!termMode"
          ref="detailsRef"
          :glossary="currentGlossary"
          :loading="detailLoading"
          @add-child-term="openCreateChildTerm"
          @add-term="openCreateTerm"
          @add-terms="openCreateTerms"
          @delete-term="confirmDeleteTerm"
          @edit-term="openEditTerm"
          @export-knowledge="exportKnowledge"
          @toggle-sidebar="toggleSidebar" />

        <GlossaryTermDetailPanel
          v-else
          :fqn="parsedRoute.fqn"
          :side-bar-open="sideBarOpen"
          :show-toggle="true"
          :tab="parsedRoute.tab"
          @structure-changed="onTermStructureChanged"
          @toggle-sidebar="toggleSidebar" />
      </div>
    </div>

    <Sheet v-model:open="relationsOpen">
      <SheetContent
        class="flex w-full flex-col gap-0 p-0 data-[side=right]:sm:max-w-4xl"
        data-testid="glossary-relations-sheet"
      >
        <SheetHeader class="shrink-0 gap-1 border-b px-5 py-4">
          <SheetTitle class="text-base">术语关系</SheetTitle>
          <SheetDescription class="text-sm text-muted-foreground">
            定义术语间的语义关系类型，约束术语关系边的建模。
          </SheetDescription>
        </SheetHeader>
        <div class="min-h-0 flex-1 overflow-hidden px-5 py-3">
          <GlossaryTermRelationsPanel />
        </div>
      </SheetContent>
    </Sheet>

    <GlossaryFormDialog ref="glossaryDialogRef" @saved="onGlossarySaved" />
    <GlossaryTermFormDialog ref="termDialogRef" :glossary="currentGlossary" @saved="onTermSaved" />
    <OntologyPackDialog v-model:open="packOpen" />
    <GlossaryTermBulkAddDialog
      v-model:open="bulkTermsOpen"
      :glossary="currentGlossary"
      @saved="onTermsBulkSaved" />
    <EntityImportDialog
      v-if="csvTarget"
      v-model="csvOpen"
      :collection="csvTarget.collection"
      :entity-type="csvTarget.entityType" />
  </main>
</template>

<script lang="ts" setup>
import { FileSpreadsheetIcon, PackageIcon, UploadIcon } from "lucide-vue-next";
import { AnimatePresence, Motion } from "motion-v";
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { useUserStore } from "@/framework/stores";
import {
  createGovernanceExport,
  type GovernanceExportKind,
} from "@/ontology/api/governance/governanceExport";
import { type Glossary, type GlossaryTerm, metadataClient } from "@/ontology/api/om";
import EntityImportDialog from "@/ontology/components/common/EntityImportDialog.vue";
import OntologyPackDialog from "@/ontology/components/governance/OntologyPackDialog.vue";
import GlossaryDetails from "@/ontology/components/om/governance/glossary/GlossaryDetails.vue";
import GlossaryFormDialog from "@/ontology/components/om/governance/glossary/GlossaryFormDialog.vue";
import GlossaryTermBulkAddDialog from "@/ontology/components/om/governance/glossary/GlossaryTermBulkAddDialog.vue";
import GlossaryTermFormDialog from "@/ontology/components/om/governance/glossary/GlossaryTermFormDialog.vue";
import GlossaryTermRelationsPanel from "@/ontology/components/om/governance/glossary/GlossaryTermRelationsPanel.vue";
import GlossaryTreeNav from "@/ontology/components/om/governance/glossary/GlossaryTreeNav.vue";
import {
  canDeleteGlossary,
  canManageGlossaryTerm,
  glossaryDisplayName,
  isSystemProvider,
  normalizeGlossaryFqn,
} from "@/ontology/components/om/governance/glossary/glossary-utils";
import { useGlossary } from "@/ontology/components/om/governance/glossary/use-glossary";
import GlossaryTermDetailPanel from "@/ontology/components/om/governance/glossary/term-details/GlossaryTermDetailPanel.vue";
import {
  parseGlossaryTermDetailRouteParam,
  termDetailPath,
} from "@/ontology/components/om/governance/glossary/term-details/glossary-term-detail-types";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import {
  CSV_CAPABLE_ENTITY_TYPES,
  ENTITY_DETAIL_REGISTRY,
} from "@/ontology/config/entityDetailRegistry";

const route = useRoute();
const router = useRouter();

const {
  currentGlossary,
  detailLoading,
  glossaries,
  listError,
  listLoading,
  loadGlossaries,
  loadGlossaryDetail,
  selectedGlossaryFqn,
  selectGlossary,
  sideBarOpen,
  toggleSidebar,
} = useGlossary();

const userStore = useUserStore();
const messageBox = useMessageBox();
const glossaryDialogRef = ref<InstanceType<typeof GlossaryFormDialog>>();
const termDialogRef = ref<InstanceType<typeof GlossaryTermFormDialog>>();
const detailsRef = ref<InstanceType<typeof GlossaryDetails>>();
const treeNavRef = ref<InstanceType<typeof GlossaryTreeNav>>();

// T2：关系类型入口迁左侧列表头部按钮（右侧抽屉承载），权限码沿用退役菜单叶
// （relation-type:read）；导入动作迁页头，权限码 glossary-pack:read
const canViewRelations = computed(() => userStore.hasPermission("ontology:relation-type:read"));
const canImport = computed(() => userStore.hasPermission("ontology:glossary-pack:read"));

// ---------------------------------------------------------------------------
// 列表/术语详情合并页模式：路径含术语 FQN 时右侧切换为术语详情面板
// ---------------------------------------------------------------------------

const parsedRoute = computed(() => parseGlossaryTermDetailRouteParam(route.params.fqn));
const termMode = computed(() => parsedRoute.value.fqn !== "");
const selectedTermFqn = computed(() => (termMode.value ? parsedRoute.value.fqn : ""));

/** 术语模式下按最长前缀从库列表定位所属库，驱动树选中高亮 */
const treeSelectedGlossaryFqn = computed(() => {
  if (!termMode.value) {
    return selectedGlossaryFqn.value;
  }
  const termFqn = selectedTermFqn.value;
  let best = "";
  for (const glossary of glossaries.value) {
    const fqn = normalizeGlossaryFqn(glossary);
    if (
      fqn &&
      fqn.length > best.length &&
      (termFqn === fqn || termFqn.startsWith(`${fqn}.`))
    ) {
      best = fqn;
    }
  }
  return best;
});

watch(
  parsedRoute,
  (value) => {
    if (value.hasUnknownTab && value.fqn) {
      void router.replace({ path: termDetailPath(value.fqn), query: route.query });
    }
  },
  { immediate: true }
);

function handleGlossarySelect(fqn: string) {
  if (termMode.value) {
    void router.push({ path: "/ontology/governance/glossary", query: { glossary: fqn } });
    return;
  }
  void selectGlossary(fqn);
}

function handleTermSelect(fqn: string) {
  void router.push(termDetailPath(fqn));
}

/** 术语面板内增删改术语后刷新左侧树对应子树 */
function onTermStructureChanged(glossaryFqn: string) {
  void treeNavRef.value?.refreshGlossary(glossaryFqn);
}

const relationsOpen = ref(false);

/** 治理族四类有专属页面、不在详情注册表，补 collection/label 映射 */
const GOVERNANCE_CSV_ENTRIES = [
  { entityType: "glossary", collection: "glossaries", label: "术语表" },
  { entityType: "glossaryTerm", collection: "glossaryTerms", label: "术语" },
  { entityType: "classification", collection: "classifications", label: "分类" },
  { entityType: "metric", collection: "metrics", label: "指标" },
] as const;

/** CSV 可导入实体类型选项（能力门禁 D11：与后端 capabilities 声明对齐） */
const csvOptions = [
  ...GOVERNANCE_CSV_ENTRIES,
  ...[...CSV_CAPABLE_ENTITY_TYPES]
    .filter((entityType) => ENTITY_DETAIL_REGISTRY[entityType])
    .map((entityType) => {
      const config = ENTITY_DETAIL_REGISTRY[entityType];
      return { entityType, collection: config.collection, label: config.label };
    }),
];

const packOpen = ref(false);
const csvOpen = ref(false);
const csvTarget = ref<{ entityType: string; collection: string }>();

function openCsvImport(entityType: string) {
  const option = csvOptions.find((item) => item.entityType === entityType);
  if (!option) return;
  csvTarget.value = { entityType: option.entityType, collection: option.collection };
  csvOpen.value = true;
}

onMounted(() => {
  void loadGlossaries({ selectFirst: true });
});

function openCreateGlossary() {
  glossaryDialogRef.value?.openCreateDialog();
}

function openEditGlossary(glossary?: Glossary) {
  const target = glossary ?? currentGlossary.value;
  if (target) {
    glossaryDialogRef.value?.openEditDialog(target);
  }
}

function openCreateTerm() {
  if (!currentGlossary.value) {
    toast.error("请先选择业务术语");
    return;
  }

  if (currentGlossary.value.disabled) {
    toast.warning("业务术语已禁用，无法新增术语");
    return;
  }

  void termDialogRef.value?.openCreateDialog();
}

function openCreateChildTerm(parent: GlossaryTerm) {
  if (!currentGlossary.value) {
    toast.error("请先选择业务术语");
    return;
  }

  if (currentGlossary.value.disabled) {
    toast.warning("业务术语已禁用，无法新增术语");
    return;
  }

  void termDialogRef.value?.openCreateDialog(parent);
}

function openEditTerm(term: GlossaryTerm) {
  if (currentGlossary.value?.disabled) {
    toast.warning("业务术语已禁用，无法编辑术语");
    return;
  }

  void termDialogRef.value?.openEditDialog(term);
}

const bulkTermsOpen = ref(false);

function openCreateTerms() {
  if (!currentGlossary.value) {
    toast.error("请先选择业务术语");
    return;
  }

  if (currentGlossary.value.disabled) {
    toast.warning("业务术语已禁用，无法新增术语");
    return;
  }

  bulkTermsOpen.value = true;
}

async function onTermsBulkSaved() {
  await refreshCurrentGlossaryState();
  await refreshTermsTable();
  void treeNavRef.value?.refreshGlossary(selectedGlossaryFqn.value || undefined);
}

/** 导出治理知识（缺口③）：落创建人个人文档库；提交知识库走文档库既有审核流 */
async function exportKnowledge(kind: GovernanceExportKind) {
  try {
    const result = await createGovernanceExport(kind);
    toast.success(`已登记到我的文档库：${result.name}`, {
      description: "可稍后在文档库中提交知识库（走既有审核流）",
    });
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "导出治理知识失败");
  }
}

async function onGlossarySaved(glossary: Glossary) {
  await loadGlossaries({
    preferredFqn: normalizeGlossaryFqn(glossary),
    selectFirst: true,
  });
}

async function onTermSaved(term: GlossaryTerm, mode: "create" | "edit", parent?: GlossaryTerm) {
  if (mode === "edit") {
    detailsRef.value?.applyTermSaved(term);
    void treeNavRef.value?.refreshGlossary(selectedGlossaryFqn.value || undefined);
    return;
  }
  await refreshCurrentGlossaryState();
  if (parent) {
    await detailsRef.value?.applyChildTermSaved(parent, term);
  } else {
    await refreshTermsTable();
  }
  void treeNavRef.value?.refreshGlossary(selectedGlossaryFqn.value || undefined);
}

async function refreshCurrentGlossaryState() {
  await Promise.all([
    loadGlossaryDetail(),
    loadGlossaries({
      preferredFqn: selectedGlossaryFqn.value,
      selectFirst: true,
    }),
  ]);
}

async function refreshTermsTable() {
  await detailsRef.value?.refreshTerms(false);
}

function confirmDeleteGlossary(glossary?: Glossary) {
  const target = glossary ?? currentGlossary.value;
  if (!target?.id) {
    return;
  }

  const targetFqn = normalizeGlossaryFqn(target);
  const targetId = target.id;
  if (!canDeleteGlossary(target)) {
    toast.warning(
      isSystemProvider(target) ? "系统业务术语不允许删除" : "业务术语缺少 ID，无法删除"
    );
    return;
  }

  messageBox.value?.open({
    beforeClose: (action, done) => {
      if (action !== "confirm") {
        done();
        return;
      }

      void (async () => {
        try {
          await metadataClient.api.glossary.deleteGlossary(targetId);
          toast.success("业务术语已删除");
          done();
          await loadGlossaries({
            preferredFqn:
              targetFqn === selectedGlossaryFqn.value ? undefined : selectedGlossaryFqn.value,
            selectFirst: true,
          });
        } catch (error) {
          toast.error(error instanceof Error ? error.message : "删除业务术语失败");
          done();
        }
      })();
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确认删除业务术语 <strong>${glossaryDisplayName(target)}</strong>？该操作会递归删除业务术语下所有术语，且不可恢复。`,
    title: "删除业务术语",
    type: "warning",
  });
}

function confirmDeleteTerm(term: GlossaryTerm) {
  if (currentGlossary.value?.disabled) {
    toast.warning("业务术语已禁用，无法删除术语");
    return;
  }

  if (!canManageGlossaryTerm(currentGlossary.value, term)) {
    toast.warning(isSystemProvider(term) ? "系统术语不允许删除" : "术语缺少 ID，无法删除");
    return;
  }

  const termId = term.id;
  if (!termId) {
    toast.warning("术语缺少 ID，无法删除");
    return;
  }

  messageBox.value?.open({
    beforeClose: (action, done) => {
      if (action !== "confirm") {
        done();
        return;
      }

      void (async () => {
        try {
          await metadataClient.api.glossary.deleteGlossaryTerm(termId);
          detailsRef.value?.applyTermDeleted(term);
          toast.success("术语已删除");
          done();
          void loadGlossaryDetail();
          void treeNavRef.value?.refreshGlossary(selectedGlossaryFqn.value || undefined);
        } catch (error) {
          toast.error(error instanceof Error ? error.message : "删除术语失败");
          done();
        }
      })();
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确认删除术语 <strong>${glossaryDisplayName(term)}</strong>？该操作会递归删除其子术语，且不可恢复。`,
    title: "删除术语",
    type: "warning",
  });
}
</script>
