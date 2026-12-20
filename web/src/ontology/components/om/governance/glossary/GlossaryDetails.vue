<script lang="ts" setup>
import { BookMarkedIcon, DownloadIcon, ListPlusIcon, MenuIcon, PlusIcon } from "lucide-vue-next";
import { computed, ref } from "vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useUserStore } from "@/framework/stores";
import type { GovernanceExportKind } from "@/ontology/api/governance/governanceExport";
import type { Glossary, GlossaryTerm } from "@/ontology/api/om";
import GlossaryActivityFeed from "./GlossaryActivityFeed.vue";
import GlossaryInfoTab from "./GlossaryInfoTab.vue";
import GlossaryRelationGraphPlaceholder from "./GlossaryRelationGraphPlaceholder.vue";
import GlossaryStatusBadge from "./GlossaryStatusBadge.vue";
import GlossaryTermsTable from "./GlossaryTermsTable.vue";
import { glossaryDisplayName } from "./glossary-utils";

const props = defineProps<{
  glossary?: Glossary;
  loading?: boolean;
}>();

const emit = defineEmits<{
  addChildTerm: [parent: GlossaryTerm];
  addTerm: [];
  addTerms: [];
  deleteTerm: [term: GlossaryTerm];
  editTerm: [term: GlossaryTerm];
  exportKnowledge: [kind: GovernanceExportKind];
  toggleSidebar: [];
}>();

const activeTab = ref("info");
const termsTableRef = ref<InstanceType<typeof GlossaryTermsTable>>();
const addTermDisabled = computed(() => props.glossary?.disabled === true);

// 治理知识导出（缺口③）：kind → 后端既有读权限码（无新增权限）
const userStore = useUserStore();
const EXPORT_KINDS: Array<{ kind: GovernanceExportKind; label: string; permission: string }> = [
  { kind: "glossary", label: "业务术语导出", permission: "ontology:glossary:read" },
  { kind: "table_schema", label: "表结构手册导出", permission: "ontology:asset:read" },
  { kind: "quality_runbook", label: "质量运维手册导出", permission: "ontology:quality:read" },
];
const exportItems = computed(() =>
  EXPORT_KINDS.map((item) => ({
    ...item,
    allowed: userStore.hasPermission(item.permission),
  }))
);
const canExportKnowledge = computed(() => exportItems.value.some((item) => item.allowed));

defineExpose({
  applyChildTermSaved: (parent: GlossaryTerm, term: GlossaryTerm) =>
    termsTableRef.value?.applyChildTermSaved(parent, term),
  applyTermDeleted: (term: GlossaryTerm) => termsTableRef.value?.applyTermDeleted(term),
  applyTermSaved: (term: GlossaryTerm) => termsTableRef.value?.applyTermSaved(term),
  refreshTerms: (resetPage?: boolean) => termsTableRef.value?.refresh(resetPage),
});
</script>

<template>
  <section class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-lg bg-background shadow-xs">
    <div class="shrink-0 border-b px-4 py-4 pb-2">
      <div class="grid gap-3" v-if="loading && !glossary">
        <div class="flex items-center gap-3">
          <Skeleton class="size-8 rounded-md" />
          <Skeleton class="h-6 w-56 max-w-full" />
        </div>
      </div>

      <div class="grid gap-2" v-else-if="glossary">
        <div class="flex items-center justify-between gap-3">
          <div class="flex min-w-0 items-center gap-2">
            <Button aria-label="切换业务术语菜单" size="icon-sm" type="button" variant="ghost" @click="emit('toggleSidebar')">
              <MenuIcon class="size-5" />
            </Button>
            <div class="min-w-0">
              <div class="flex min-w-0 flex-wrap items-center gap-2">
                <h1 class="truncate text-base font-semibold" :title="glossaryDisplayName(glossary)">
                  {{ glossaryDisplayName(glossary) }}
                </h1>
                <GlossaryStatusBadge disabled v-if="glossary.disabled" />
                <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline" v-if="glossary.provider === 'system'">系统</Badge>
                <Badge class="h-6 px-2 leading-5 rounded-lg" variant="secondary" v-if="glossary.mutuallyExclusive">互斥</Badge>
              </div>
            </div>
          </div>
          <div class="flex items-center gap-2">
            <Button size="sm" type="button" :disabled="addTermDisabled" @click="emit('addTerm')">
              <PlusIcon class="size-4" />
              添加术语
            </Button>
            <Button size="sm" type="button" :disabled="addTermDisabled" @click="emit('addTerms')">
              <ListPlusIcon class="size-4" />
              批量添加术语
            </Button>
            <DropdownMenu v-if="canExportKnowledge">
              <DropdownMenuTrigger as-child>
                <Button data-testid="governance-export-trigger" size="sm" type="button" variant="outline">
                  <DownloadIcon class="size-4" />
                  导出治理知识
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" class="w-48">
                <DropdownMenuItem
                  v-for="item in exportItems"
                  :key="item.kind"
                  :data-testid="`governance-export-${item.kind}`"
                  :disabled="!item.allowed"
                  @click="item.allowed && emit('exportKnowledge', item.kind)"
                >
                  <BookMarkedIcon class="mr-2 size-4" />
                  {{ item.label }}
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
      </div>

      <div class="grid gap-4" v-else>
        <div class="flex items-center gap-2">
          <Button aria-label="切换业务术语菜单" size="icon-sm" type="button" variant="ghost" @click="emit('toggleSidebar')">
            <MenuIcon class="size-5" />
          </Button>
          <h1 class="text-xl font-semibold">业务术语详情</h1>
        </div>
        <div class="rounded-md border border-dashed p-8 text-center text-sm text-muted-foreground">请先选择或创建业务术语</div>
      </div>
    </div>

    <Tabs class="flex min-h-0 flex-1 flex-col overflow-hidden" v-model="activeTab">
      <div class="shrink-0 px-4 pt-3 pb-1.5">
        <TabsList class="min-w-80">
          <TabsTrigger class="font-normal " value="info">基础信息</TabsTrigger>
          <TabsTrigger class="font-normal" value="terms">术语</TabsTrigger>
          <TabsTrigger class="font-normal" value="relations">关系图谱</TabsTrigger>
          <TabsTrigger class="font-normal" value="activity">活动信息流</TabsTrigger>
        </TabsList>
      </div>
      <TabsContent class="m-0 min-h-0 flex-1 overflow-auto" value="info">
        <GlossaryInfoTab :glossary="glossary" />
      </TabsContent>
      <TabsContent class="m-0 flex min-h-0 flex-1 overflow-hidden" value="terms">
        <GlossaryTermsTable
          ref="termsTableRef"
          :glossary="glossary"
          @add="emit('addChildTerm', $event)"
          @delete="emit('deleteTerm', $event)"
          @edit="emit('editTerm', $event)" />
      </TabsContent>
      <TabsContent class="m-0 min-h-0 flex-1 overflow-auto" value="relations">
        <GlossaryRelationGraphPlaceholder :glossary="glossary" />
      </TabsContent>
      <TabsContent class="m-0 min-h-0 flex-1 overflow-hidden" value="activity">
        <GlossaryActivityFeed :glossary="glossary" />
      </TabsContent>
    </Tabs>
  </section>
</template>
