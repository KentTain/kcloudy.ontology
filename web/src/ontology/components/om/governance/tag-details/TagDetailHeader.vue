<script lang="ts" setup>
import {
  MoreHorizontalIcon,
  PlusIcon,
  PowerIcon,
  SquarePenIcon,
  TagIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, ref } from "vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { Classification, Tag } from "@/ontology/api/om";
import type { TagDetailPermissions } from "./tag-detail-types";
import {
  classificationFqn,
  referenceDisplayName,
  tagDisplayName,
  tagFqn,
  tagStatus,
} from "./tag-detail-types";

const props = defineProps<{
  operating?: boolean;
  parentClassification?: Classification;
  permissions: TagDetailPermissions;
  tag: Tag;
}>();

defineEmits<{
  "add-asset": [];
  delete: [];
  edit: [];
  toggleDisabled: [];
}>();

const iconFailed = ref(false);
const title = computed(() => tagDisplayName(props.tag));
const fqn = computed(() => tagFqn(props.tag));
const status = computed(() => tagStatus(props.tag));
const parentLabel = computed(() =>
  props.parentClassification
    ? tagDisplayName(props.parentClassification)
    : referenceDisplayName(props.tag.classification)
);
const subtitleParts = computed(() =>
  [
    fqn.value,
    parentLabel.value && parentLabel.value !== "-" ? `分类：${parentLabel.value}` : "",
    props.tag.version ? `v${props.tag.version}` : "",
  ].filter(Boolean)
);
const iconColor = computed(() =>
  isSafeCssColor(props.tag.style?.color) ? props.tag.style?.color : undefined
);
const iconUrl = computed(() => {
  const value = props.tag.style?.iconURL?.trim();
  if (!value || iconFailed.value) {
    return "";
  }
  return /^https?:\/\//i.test(value) || value.startsWith("/") ? value : "";
});
const ownerSummary = computed(() => {
  const owners = props.tag.owners ?? [];
  return owners.length ? owners.map(referenceDisplayName).join("、") : "";
});
const canEdit = computed(() => props.permissions.EditAll && !props.operating);
const canToggle = computed(() => props.permissions.ToggleDisabled && !props.operating);
const canDelete = computed(() => props.permissions.Delete && !props.operating);

function isSafeCssColor(value?: string) {
  if (!value) {
    return false;
  }
  return (
    /^#[0-9a-f]{3,8}$/i.test(value) ||
    /^rgb(a)?\([\d\s.,%]+\)$/i.test(value) ||
    /^[a-z]+$/i.test(value)
  );
}

void [
  Badge,
  Button,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  MoreHorizontalIcon,
  PlusIcon,
  PowerIcon,
  SquarePenIcon,
  TagIcon,
  Trash2Icon,
  canDelete,
  canEdit,
  canToggle,
  classificationFqn,
  fqn,
  iconColor,
  iconUrl,
  ownerSummary,
  status,
  subtitleParts,
  title,
];
</script>

<template>
  <header class="shrink-0 space-y-4">
    <div class="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
      <div class="flex min-w-0 items-start gap-3">
        <div
          class="flex size-12 shrink-0 items-center justify-center overflow-hidden rounded-lg border bg-background text-primary"
          :style="iconColor ? { borderColor: `${iconColor}55`, color: iconColor } : undefined">
          <img class="size-7 object-contain" v-if="iconUrl" :alt="title" :src="iconUrl" @error="iconFailed = true" />
          <TagIcon class="size-6" v-else />
        </div>
        <div class="min-w-0 space-y-2">
          <div class="flex min-w-0 flex-wrap items-center gap-2">
            <h1 class="truncate text-xl font-semibold tracking-normal" :title="title">{{ title }}</h1>
            <Badge class="h-6 rounded-lg px-2 leading-5" :variant="status.variant">{{ status.label }}</Badge>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline" v-if="tag.provider === 'system'">系统</Badge>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary" v-if="tag.mutuallyExclusive">互斥</Badge>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary" v-if="tag.deprecated">已废弃</Badge>
          </div>
          <p class="break-all text-xs text-muted-foreground">
            {{ subtitleParts.join(" · ") || classificationFqn(tag.classification) || "tag" }}
          </p>
          <p class="truncate text-xs text-muted-foreground" v-if="ownerSummary" :title="ownerSummary">所有者：{{ ownerSummary }}</p>
        </div>
      </div>

      <div class="flex shrink-0 flex-wrap items-center gap-2">
        <Button type="button" :disabled="!canEdit" @click="$emit('edit')">
          <SquarePenIcon class="size-4" />
          编辑
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button aria-label="更多操作" size="icon" type="button" variant="outline">
              <MoreHorizontalIcon class="size-4" />
              <span class="sr-only">更多操作</span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" class="w-44">
            <DropdownMenuItem :disabled="!canEdit" @click="$emit('add-asset')">
              <PlusIcon class="mr-2 size-4" />
              添加资产
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="!canToggle" @click="$emit('toggleDisabled')">
              <PowerIcon class="mr-2 size-4" />
              {{ tag.disabled ? "启用标签" : "禁用标签" }}
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem variant="destructive" :disabled="!canDelete" @click="$emit('delete')">
              <Trash2Icon class="mr-2 size-4" />
              删除标签
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  </header>
</template>
