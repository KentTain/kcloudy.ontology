<script lang="ts" setup>
import { computed } from "vue";
import { Badge, type BadgeVariants } from "@/components/ui/badge";
import type { EntityReference, Glossary, TagLabel } from "@/ontology/api/om";
import {
  entityReferenceDisplayName,
  formatMetadataTime,
  stripHtml,
  tagDisplayName,
} from "./glossary-utils";

type BadgeVariant = NonNullable<BadgeVariants["variant"]>;

interface BadgeItem {
  key: string;
  label: string;
  variant: BadgeVariant;
}

interface BasicInfoRow {
  items?: BadgeItem[];
  key: string;
  label: string;
  multiline?: boolean;
  value?: string;
}

const props = defineProps<{
  glossary?: Glossary;
}>();

const description = computed(() => stripHtml(props.glossary?.description));

const basicInfoRows = computed<BasicInfoRow[]>(() => {
  if (!props.glossary) {
    return [];
  }

  return [
    {
      items: referenceBadgeItems(props.glossary.owners),
      key: "owners",
      label: "所有者",
    },
    {
      items: referenceBadgeItems(props.glossary.domains),
      key: "domains",
      label: "域",
    },
    {
      items: referenceBadgeItems(props.glossary.reviewers),
      key: "reviewers",
      label: "审核者",
    },
    {
      items: tagBadgeItems(props.glossary.tags),
      key: "tags",
      label: "标签",
    },
    {
      key: "termCount",
      label: "术语数量",
      value: String(props.glossary.termCount ?? 0),
    },
    {
      key: "usageCount",
      label: "使用次数",
      value: String(props.glossary.usageCount ?? 0),
    },
    {
      key: "updatedBy",
      label: "更新人",
      value: props.glossary.updatedBy || "--",
    },
    {
      key: "updatedAt",
      label: "更新时间",
      value: formatMetadataTime(props.glossary.updatedAt),
    },
    {
      key: "description",
      label: "描述",
      multiline: true,
      value: description.value || "暂无描述",
    },
  ];
});

function referenceBadgeItems(values?: EntityReference[]): BadgeItem[] {
  return (values ?? []).map((item) => ({
    key: item.id || item.fullyQualifiedName || item.name || entityReferenceDisplayName(item),
    label: entityReferenceDisplayName(item),
    variant: "secondary",
  }));
}

function tagBadgeItems(tags?: TagLabel[]): BadgeItem[] {
  return (tags ?? []).map((tag) => ({
    key: tag.tagFQN || tag.name || tag.displayName || "-",
    label: tagDisplayName(tag),
    variant: "outline",
  }));
}

function isLastBasicInfoGridRow(index: number) {
  return index === basicInfoRows.value.length - 1;
}
</script>

<template>
  <section class="pb-4 px-4.5" v-if="glossary">
    <div class="overflow-hidden rounded-lg border bg-background">
      <div class="border-b bg-muted/60 px-4 py-3">
        <h2 class="text-sm font-medium">基础信息</h2>
      </div>

      <div class="grid md:grid-cols-2">
        <div
          class="flex min-w-0 items-start justify-between gap-4 border-border/70 px-4 py-3"
          v-for="(row, index) in basicInfoRows"
          :key="row.key"
          :class="[
            isLastBasicInfoGridRow(index) ? '' : 'border-b',
            row.multiline ? 'md:col-span-2' : 'md:odd:border-r',
          ]">
          <p class="shrink-0 truncate text-[13px] font-medium text-muted-foreground">{{ row.label }}:</p>
          <div class="flex min-w-0 flex-1 flex-wrap justify-end gap-1.5" v-if="row.items">
            <Badge class="h-6 max-w-full rounded-lg px-2 leading-5" v-for="item in row.items" :key="item.key" :title="item.label" :variant="item.variant">
              <span class="truncate">{{ item.label }}</span>
            </Badge>
            <span class="text-sm text-muted-foreground" v-if="row.items.length === 0">--</span>
          </div>
          <p
            class="min-w-0 flex-1 text-right text-sm leading-6"
            v-else
            :class="row.multiline ? 'whitespace-pre-wrap wrap-break-word text-left text-foreground' : 'truncate font-medium text-foreground'"
            :title="row.value">
            {{ row.value }}
          </p>
        </div>
      </div>
    </div>
  </section>
  <div class="flex flex-1 items-center justify-center rounded-md border border-dashed p-8 text-sm text-muted-foreground" v-else>请先选择或创建业务术语</div>
</template>
