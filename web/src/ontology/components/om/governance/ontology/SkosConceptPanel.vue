<template>
  <div class="flex h-full min-h-0 flex-col gap-4 overflow-y-auto">
    <!-- 体系 -->
    <section class="flex flex-col gap-2">
      <div class="flex items-center justify-between gap-2">
        <div>
          <h2 class="text-sm font-semibold">体系</h2>
          <p class="text-xs text-muted-foreground">SKOS ConceptScheme，组织一组相关概念。</p>
        </div>
        <div class="flex items-center gap-2">
          <div class="relative w-48">
            <SearchIcon class="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              v-model="schemeSearch"
              class="h-8 pl-8"
              placeholder="搜索显示名"
              data-testid="skos-scheme-search"
              @input="onSchemeSearchInput" />
          </div>
          <Button v-if="canWrite" size="sm" variant="outline" data-testid="skos-import" @click="openImport">
            <DownloadIcon class="size-4" />
            从术语库导入
          </Button>
          <Button v-if="canWrite" size="sm" data-testid="skos-scheme-create" @click="openSchemeCreate">
            <PlusIcon class="size-4" />
            新建体系
          </Button>
        </div>
      </div>
      <div class="rounded-md border">
        <Table data-testid="skos-scheme-table">
          <TableHeader>
            <TableRow>
              <TableHead class="w-40">显示名</TableHead>
              <TableHead>描述</TableHead>
              <TableHead class="w-20">状态</TableHead>
              <TableHead class="w-36">来源</TableHead>
              <TableHead class="w-16 text-right">版本</TableHead>
              <TableHead v-if="canWrite" class="w-24 text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-if="schemes.length === 0">
              <TableCell :colspan="canWrite ? 6 : 5" class="h-16 text-center text-muted-foreground">
                {{ schemeLoading ? "加载中..." : "暂无体系，点击「新建体系」或从术语库导入" }}
              </TableCell>
            </TableRow>
            <TableRow v-for="item in schemes" :key="item.id">
              <TableCell class="font-medium">{{ item.prefLabel }}</TableCell>
              <TableCell class="text-muted-foreground">{{ item.description || "—" }}</TableCell>
              <TableCell>
                <Badge :variant="item.status === 'PUBLISHED' ? 'default' : 'secondary'">
                  {{ item.status === "PUBLISHED" ? "已发布" : "草稿" }}
                </Badge>
              </TableCell>
              <TableCell class="text-muted-foreground">
                {{ item.glossaryFqn ? `术语库 ${item.glossaryFqn}` : "—" }}
              </TableCell>
              <TableCell class="text-right text-muted-foreground">v{{ item.version }}</TableCell>
              <TableCell v-if="canWrite" class="text-right">
                <Button variant="ghost" size="sm" @click="openSchemeEdit(item)">编辑</Button>
                <Button
                  variant="ghost"
                  size="sm"
                  class="text-destructive"
                  :disabled="operatingIds.has(item.id)"
                  @click="openSchemeDelete(item)">
                  删除
                </Button>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </section>

    <!-- 概念 -->
    <section class="flex flex-col gap-2">
      <div class="flex items-center justify-between gap-2">
        <div>
          <h2 class="text-sm font-semibold">概念</h2>
          <p class="text-xs text-muted-foreground">SKOS Concept，归属体系，上级/下级构成层级。</p>
        </div>
        <div class="flex items-center gap-2">
          <div class="relative w-48">
            <SearchIcon class="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              v-model="conceptSearch"
              class="h-8 pl-8"
              placeholder="搜索显示名"
              data-testid="skos-concept-search"
              @input="onConceptSearchInput" />
          </div>
          <Button v-if="canWrite" size="sm" data-testid="skos-concept-create" @click="openConceptCreate">
            <PlusIcon class="size-4" />
            新建概念
          </Button>
        </div>
      </div>
      <div class="rounded-md border">
        <Table data-testid="skos-concept-table">
          <TableHeader>
            <TableRow>
              <TableHead class="w-40">显示名</TableHead>
              <TableHead class="w-36">别名</TableHead>
              <TableHead>定义</TableHead>
              <TableHead class="w-32">所属体系</TableHead>
              <TableHead class="w-28">上级</TableHead>
              <TableHead class="w-20">状态</TableHead>
              <TableHead class="w-16 text-right">版本</TableHead>
              <TableHead v-if="canWrite" class="w-24 text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-if="concepts.length === 0">
              <TableCell :colspan="canWrite ? 8 : 7" class="h-16 text-center text-muted-foreground">
                {{ conceptLoading ? "加载中..." : "暂无概念，点击「新建概念」或从术语库导入" }}
              </TableCell>
            </TableRow>
            <TableRow v-for="item in concepts" :key="item.id">
              <TableCell class="font-medium">{{ item.prefLabel }}</TableCell>
              <TableCell>
                <template v-if="item.altLabel.length">
                  <Badge v-for="alt in item.altLabel" :key="alt" variant="secondary" class="mr-1">
                    {{ alt }}
                  </Badge>
                </template>
                <span v-else class="text-muted-foreground">—</span>
              </TableCell>
              <TableCell class="text-muted-foreground">{{ item.definition.join("；") || "—" }}</TableCell>
              <TableCell>{{ displayScheme(item.scheme) }}</TableCell>
              <TableCell>{{ displayRefs(item.broader) }}</TableCell>
              <TableCell>
                <Badge :variant="item.status === 'PUBLISHED' ? 'default' : 'secondary'">
                  {{ item.status === "PUBLISHED" ? "已发布" : "草稿" }}
                </Badge>
              </TableCell>
              <TableCell class="text-right text-muted-foreground">v{{ item.version }}</TableCell>
              <TableCell v-if="canWrite" class="text-right">
                <Button variant="ghost" size="sm" @click="openConceptEdit(item)">编辑</Button>
                <Button
                  variant="ghost"
                  size="sm"
                  class="text-destructive"
                  :disabled="operatingIds.has(item.id)"
                  @click="openConceptDelete(item)">
                  删除
                </Button>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </section>

    <SkosSchemeFormDialog ref="schemeDialogRef" @saved="refreshAll" />
    <SkosConceptFormDialog
      ref="conceptDialogRef"
      :scheme-options="allSchemes"
      :concept-options="allConcepts"
      @saved="refreshAll" />
    <SkosImportDialog ref="importDialogRef" @saved="refreshAll" />
  </div>
</template>

<script lang="ts" setup>
import { DownloadIcon, PlusIcon, SearchIcon } from "lucide-vue-next";
import { computed, onMounted, ref, shallowRef } from "vue";
import { toast } from "vue-sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useUserStore } from "@/framework/stores";
import {
  deleteWorkspaceConcept,
  deleteWorkspaceConceptScheme,
  listWorkspaceConceptSchemes,
  listWorkspaceConcepts,
  type WorkspaceConcept,
  type WorkspaceConceptScheme,
} from "@/ontology/api/governance/workspaceSkos";
import SkosConceptFormDialog from "@/ontology/components/om/governance/ontology/SkosConceptFormDialog.vue";
import SkosImportDialog from "@/ontology/components/om/governance/ontology/SkosImportDialog.vue";
import SkosSchemeFormDialog from "@/ontology/components/om/governance/ontology/SkosSchemeFormDialog.vue";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

defineOptions({ name: "SkosConceptPanel" });

const SEARCH_DEBOUNCE_MS = 300;

const userStore = useUserStore();
const messageBox = useMessageBox();
const canWrite = computed(() => userStore.hasPermission("ontology:skos:write"));

const allSchemes = ref<WorkspaceConceptScheme[]>([]);
const allConcepts = ref<WorkspaceConcept[]>([]);
const schemes = ref<WorkspaceConceptScheme[]>([]);
const concepts = ref<WorkspaceConcept[]>([]);
const schemeLoading = ref(false);
const conceptLoading = ref(false);
const schemeSearch = ref("");
const conceptSearch = ref("");
const operatingIds = shallowRef(new Set<string>());
const schemeDialogRef = ref<InstanceType<typeof SkosSchemeFormDialog>>();
const conceptDialogRef = ref<InstanceType<typeof SkosConceptFormDialog>>();
const importDialogRef = ref<InstanceType<typeof SkosImportDialog>>();

let schemeSearchTimer: ReturnType<typeof setTimeout> | undefined;
let conceptSearchTimer: ReturnType<typeof setTimeout> | undefined;

/** 引用展示：资源 id 优先映射已加载概念显示名，外部 URI 原样 */
function displayRef(ref: string): string {
  const matched = allConcepts.value.find((item) => item.id === ref);
  return matched ? matched.prefLabel : ref;
}

function displayRefs(refs: string[]): string {
  return refs.length ? refs.map(displayRef).join("、") : "—";
}

function displayScheme(scheme: string | null): string {
  if (!scheme) {
    return "—";
  }
  const matched = allSchemes.value.find((item) => item.id === scheme);
  return matched ? matched.prefLabel : scheme;
}

async function loadSchemes() {
  schemeLoading.value = true;
  try {
    allSchemes.value = await listWorkspaceConceptSchemes();
    schemes.value = schemeSearch.value
      ? allSchemes.value.filter((item) => item.prefLabel.includes(schemeSearch.value))
      : allSchemes.value;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "体系列表加载失败");
  } finally {
    schemeLoading.value = false;
  }
}

async function loadConcepts() {
  conceptLoading.value = true;
  try {
    allConcepts.value = await listWorkspaceConcepts();
    concepts.value = conceptSearch.value
      ? allConcepts.value.filter((item) => item.prefLabel.includes(conceptSearch.value))
      : allConcepts.value;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "概念列表加载失败");
  } finally {
    conceptLoading.value = false;
  }
}

function onSchemeSearchInput() {
  clearTimeout(schemeSearchTimer);
  schemeSearchTimer = setTimeout(() => void loadSchemes(), SEARCH_DEBOUNCE_MS);
}

function onConceptSearchInput() {
  clearTimeout(conceptSearchTimer);
  conceptSearchTimer = setTimeout(() => void loadConcepts(), SEARCH_DEBOUNCE_MS);
}

async function refreshAll() {
  await Promise.all([loadSchemes(), loadConcepts()]);
}

function openSchemeCreate() {
  schemeDialogRef.value?.openCreateDialog();
}

function openSchemeEdit(target: WorkspaceConceptScheme) {
  schemeDialogRef.value?.openEditDialog(target);
}

function openConceptCreate() {
  conceptDialogRef.value?.openCreateDialog();
}

function openConceptEdit(target: WorkspaceConcept) {
  conceptDialogRef.value?.openEditDialog(target);
}

function openImport() {
  importDialogRef.value?.openDialog();
}

function setOperating(id: string, operating: boolean) {
  const next = new Set(operatingIds.value);
  if (operating) {
    next.add(id);
  } else {
    next.delete(id);
  }
  operatingIds.value = next;
}

function openSchemeDelete(target: WorkspaceConceptScheme) {
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void removeScheme(target).finally(done);
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确定删除体系「${target.prefLabel}」吗？体系下仍有概念时删除会被拒绝。`,
    title: "确认删除",
    type: "warning",
  });
}

async function removeScheme(target: WorkspaceConceptScheme) {
  setOperating(target.id, true);
  try {
    await deleteWorkspaceConceptScheme(target.id);
    toast.success("体系已删除");
    await refreshAll();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除失败");
  } finally {
    setOperating(target.id, false);
  }
}

function openConceptDelete(target: WorkspaceConcept) {
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void removeConcept(target).finally(done);
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确定删除概念「${target.prefLabel}」吗？`,
    title: "确认删除",
    type: "warning",
  });
}

async function removeConcept(target: WorkspaceConcept) {
  setOperating(target.id, true);
  try {
    await deleteWorkspaceConcept(target.id);
    toast.success("概念已删除");
    await refreshAll();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除失败");
  } finally {
    setOperating(target.id, false);
  }
}

onMounted(() => {
  void refreshAll();
});
</script>
