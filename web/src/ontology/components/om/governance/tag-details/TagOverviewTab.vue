<script lang="ts" setup>
import { computed } from "vue";
import { RouterLink } from "vue-router";
import { Badge, type BadgeVariants } from "@/components/ui/badge";
import type { Classification, EntityReference, Tag } from "@/ontology/api/om";
import {
  classificationFqn,
  formatDateTime,
  referenceDisplayName,
  stripHtml,
  tagDetailPath,
  tagDisplayName,
  tagStatus,
} from "./tag-detail-types";

type BadgeVariant = NonNullable<BadgeVariants["variant"]>;

interface BadgeItem {
  key: string;
  label: string;
  to?: string;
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
  parentClassification?: Classification;
  tag: Tag;
}>();

const description = computed(() => stripHtml(props.tag.description));
const classificationLabel = computed(() =>
  props.parentClassification
    ? tagDisplayName(props.parentClassification)
    : referenceDisplayName(props.tag.classification)
);
const status = computed(() => tagStatus(props.tag));
const basicInfoRows = computed<BasicInfoRow[]>(() => [
  {
    items: referenceBadgeItems(props.tag.domains),
    key: "domains",
    label: "域",
  },
  {
    items: referenceBadgeItems(props.tag.owners),
    key: "owners",
    label: "所有者",
  },
  {
    key: "classification",
    label: "所属分类",
    value: classificationLabel.value,
  },
  {
    items: props.tag.parent
      ? [
          {
            key:
              props.tag.parent.id ||
              props.tag.parent.fullyQualifiedName ||
              props.tag.parent.name ||
              "parent",
            label: referenceDisplayName(props.tag.parent),
            to:
              props.tag.parent.fullyQualifiedName || props.tag.parent.name
                ? tagDetailPath(props.tag.parent.fullyQualifiedName || props.tag.parent.name || "")
                : undefined,
            variant: "secondary",
          },
        ]
      : [],
    key: "parent",
    label: "父标签",
  },
  {
    items: referenceBadgeItems(props.tag.reviewers),
    key: "reviewers",
    label: "审核人",
  },
  {
    key: "usageCount",
    label: "使用次数",
    value: props.tag.usageCount === undefined ? "-" : String(props.tag.usageCount),
  },
  {
    key: "updatedAt",
    label: "更新时间",
    value: formatDateTime(props.tag.updatedAt),
  },
  { key: "updatedBy", label: "更新人", value: props.tag.updatedBy || "-" },
  {
    items: [
      {
        key: status.value.label,
        label: status.value.label,
        variant: status.value.variant,
      },
    ],
    key: "status",
    label: "状态",
  },
  {
    key: "version",
    label: "版本",
    value: props.tag.version ? `v${props.tag.version}` : "-",
  },
  {
    key: "description",
    label: "描述",
    multiline: true,
    value: description.value || "暂无描述",
  },
]);

function referenceBadgeItems(values?: EntityReference[]) {
  return (values ?? []).map((item) => ({
    key: item.id || item.fullyQualifiedName || item.name || referenceDisplayName(item),
    label: referenceDisplayName(item),
    variant: "secondary" as const,
  }));
}

function isLastBasicInfoGridRow(index: number) {
  const length = basicInfoRows.value.length;
  return index >= length - (length % 2 === 0 ? 2 : 1);
}

void [Badge, RouterLink, basicInfoRows, classificationFqn, isLastBasicInfoGridRow];
</script>

<template>
  <section class="pb-4">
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
              <RouterLink class="min-w-0 truncate hover:underline" v-if="item.to" :to="item.to">
                {{ item.label }}
              </RouterLink>
              <span class="truncate" v-else>{{ item.label }}</span>
            </Badge>
            <span class="text-sm text-muted-foreground" v-if="row.items.length === 0">-</span>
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
</template>
