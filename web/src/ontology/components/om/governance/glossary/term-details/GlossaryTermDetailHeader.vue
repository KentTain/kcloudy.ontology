<script lang="ts" setup>
import {
  BookOpenTextIcon,
  DatabaseIcon,
  MenuIcon,
  MoreHorizontalIcon,
  PlusIcon,
  SquarePenIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { Glossary, GlossaryTerm } from "@/ontology/api/om";
import GlossaryStatusBadge from "../GlossaryStatusBadge.vue";
import { normalizeGlossaryFqn } from "../glossary-utils";
import type { GlossaryTermDetailPermissions } from "./glossary-term-detail-types";
import {
  isSafeCssColor,
  referenceDisplayName,
  termDisplayName,
  termFqn,
} from "./glossary-term-detail-types";

const props = defineProps<{
  glossary?: Glossary;
  operating?: boolean;
  permissions: GlossaryTermDetailPermissions;
  /** 合并页内嵌时提供左侧树开合入口（收起后仍可展开） */
  showSidebarToggle?: boolean;
  sideBarOpen?: boolean;
  term: GlossaryTerm;
}>();

defineEmits<{
  "add-asset": [];
  "add-term": [];
  delete: [];
  edit: [];
  "toggle-sidebar": [];
}>();

const iconFailed = ref(false);
const title = computed(() => termDisplayName(props.term));
const fqn = computed(() => termFqn(props.term));
const iconColor = computed(() =>
  isSafeCssColor(props.term.style?.color) ? props.term.style?.color : undefined
);
const iconUrl = computed(() => {
  const value = props.term.style?.iconURL?.trim();
  return value && !iconFailed.value && (/^https?:\/\//i.test(value) || value.startsWith("/"))
    ? value
    : "";
});
const subtitleParts = computed(() =>
  [
    fqn.value,
    props.glossary ? `术语表：${termDisplayName(props.glossary)}` : "",
    props.term.parent ? `父术语：${referenceDisplayName(props.term.parent)}` : "",
    props.term.version === undefined ? "" : `v${props.term.version}`,
  ].filter(Boolean)
);
const canEdit = computed(() => props.permissions.EditAll && !props.operating);
const canAddAsset = computed(() => props.permissions.EditAll && !props.operating);
const canAddTerm = computed(
  () => Boolean(props.glossary) && props.permissions.Create && !props.operating
);
const canDelete = computed(() => props.permissions.Delete && !props.operating);

watch(
  () => props.term.style?.iconURL,
  () => {
    iconFailed.value = false;
  }
);

void [
  Badge,
  BookOpenTextIcon,
  Button,
  DatabaseIcon,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  GlossaryStatusBadge,
  MenuIcon,
  MoreHorizontalIcon,
  PlusIcon,
  SquarePenIcon,
  Trash2Icon,
  canAddAsset,
  canAddTerm,
  canDelete,
  canEdit,
  fqn,
  iconColor,
  iconUrl,
  normalizeGlossaryFqn,
  subtitleParts,
  title,
];
</script>

<template>
  <header class="shrink-0 space-y-4">
    <div class="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
      <div class="flex min-w-0 items-start gap-3">
        <Button
          v-if="showSidebarToggle"
          :aria-label="sideBarOpen ? '收起业务术语菜单' : '展开业务术语菜单'"
          size="icon-sm"
          type="button"
          variant="ghost"
          @click="$emit('toggle-sidebar')">
          <MenuIcon class="size-5" />
        </Button>
        <div
          class="flex size-12 shrink-0 items-center justify-center overflow-hidden rounded-lg border bg-background text-primary"
          :style="iconColor ? { borderColor: `${iconColor}55`, color: iconColor } : undefined">
          <img class="size-7 object-contain" v-if="iconUrl" :alt="title" :src="iconUrl" @error="iconFailed = true" />
          <BookOpenTextIcon class="size-6" v-else />
        </div>

        <div class="min-w-0 space-y-2">
          <div class="flex min-w-0 flex-wrap items-center gap-2">
            <h1 class="truncate text-xl font-semibold tracking-normal" :title="title">{{ title }}</h1>
            <GlossaryStatusBadge :deleted="term.deleted" :disabled="term.disabled" :status="term.entityStatus" />
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline" v-if="term.provider === 'system'">系统</Badge>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary" v-if="term.mutuallyExclusive">互斥</Badge>
          </div>
          <p class="break-all text-xs text-muted-foreground">{{ subtitleParts.join(" · ") || "glossaryTerm" }}</p>
        </div>
      </div>

      <div class="flex shrink-0 flex-wrap items-center gap-2">
        <Button type="button" :disabled="!canEdit" @click="$emit('edit')">
          <SquarePenIcon class="size-4" />
          编辑
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button aria-label="更多操作" class="data-[state=open]:bg-muted" size="icon" title="更多操作" type="button" variant="outline">
              <MoreHorizontalIcon class="size-4" />
              <span class="sr-only">更多操作</span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" class="w-44">
            <DropdownMenuItem :disabled="!canAddTerm" @click="$emit('add-term')">
              <PlusIcon class="mr-2 size-4" />
              新增术语
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="!canAddAsset" @click="$emit('add-asset')">
              <DatabaseIcon class="mr-2 size-4" />
              添加资产
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem variant="destructive" :disabled="!canDelete" @click="$emit('delete')">
              <Trash2Icon class="mr-2 size-4" />
              删除术语
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  </header>
</template>
