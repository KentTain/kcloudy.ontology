<script lang="ts" setup>
import { computed } from "vue";
import { Badge, type BadgeVariants } from "@/components/ui/badge";
import type { DatabaseEntity } from "@/ontology/api/om";
import {
  databaseDisplayName,
  formatDateTime,
  getDatabaseCertificationTag,
  getNonSystemTags,
  getTierTag,
  stripHtml,
  tagLabel,
} from "./database-detail-types";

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
  database: DatabaseEntity;
}>();

const description = computed(() => stripHtml(props.database.description));
const tierTag = computed(() => getTierTag(props.database.tags));
const certificationTag = computed(() => getDatabaseCertificationTag(props.database));
const normalTags = computed(() =>
  getNonSystemTags(props.database.tags).filter((tag) => tag.source !== "Glossary")
);
const glossaryTags = computed(() =>
  (props.database.tags ?? []).filter((tag) => tag.source === "Glossary")
);

const basicInfoRows = computed<BasicInfoRow[]>(() => [
  {
    key: "service",
    label: "服务",
    value: databaseDisplayName(props.database.service),
  },
  {
    key: "serviceType",
    label: "服务类型",
    value: props.database.serviceType || "-",
  },
  {
    items: referenceBadgeItems(props.database.owners),
    key: "owners",
    label: "所有者",
  },
  {
    items: referenceBadgeItems(props.database.domains),
    key: "domains",
    label: "域",
  },
  {
    items: referenceBadgeItems(props.database.dataProducts),
    key: "dataProducts",
    label: "数据产品",
  },
  {
    items: tagBadgeItems(normalTags.value).map((tag) => ({
      key: tag.key,
      label: tag.label,
      variant: "outline",
    })),
    key: "tags",
    label: "标签",
  },
  {
    items: tagBadgeItems(glossaryTags.value).map((tag) => ({
      key: tag.key,
      label: tag.label,
      variant: "outline",
    })),
    key: "glossaryTerms",
    label: "术语",
  },
  {
    items: tierTag.value
      ? [
          {
            key: tierTag.value.tagFQN || "tier",
            label: tagLabel(tierTag.value),
            variant: "outline",
          },
        ]
      : [],
    key: "tier",
    label: "分级",
  },
  {
    items: certificationTag.value
      ? [
          {
            key: certificationTag.value.tagFQN || "certification",
            label: tagLabel(certificationTag.value),
            variant: "default",
          },
        ]
      : [],
    key: "certification",
    label: "认证",
  },
  // {
  // 	key: "followers",
  // 	label: "关注人数",
  // 	value: formatCount(props.database.followers?.length ?? 0),
  // },
  {
    key: "updatedAt",
    label: "更新时间",
    value: formatDateTime(props.database.updatedAt),
  },
  { key: "updatedBy", label: "更新人", value: props.database.updatedBy || "-" },

  {
    items: [
      {
        key: props.database.deleted ? "deleted" : "active",
        label: props.database.deleted ? "已删除" : "生效中",
        variant: props.database.deleted ? "secondary" : "default",
      },
    ],
    key: "status",
    label: "状态",
  },
  {
    key: "description",
    label: "描述",
    multiline: true,
    value: description.value || "暂无描述",
  },
]);

function referenceBadgeItems(
  values?: Array<{
    displayName?: string;
    id?: string;
    name?: string;
    fullyQualifiedName?: string;
  }>
): BadgeItem[] {
  return (values ?? []).map((item) => ({
    key: item.id || item.fullyQualifiedName || item.name || databaseDisplayName(item),
    label: databaseDisplayName(item),
    variant: "secondary",
  }));
}

function tagBadgeItems(
  tags?: Array<{
    displayName?: string;
    name?: string;
    tagFQN?: string;
  }>
): BadgeItem[] {
  return (tags ?? []).map((tag) => ({
    key: tag.tagFQN || tag.name || tag.displayName || "-",
    label: tagLabel(tag),
    variant: "outline",
  }));
}

function isLastBasicInfoGridRow(index: number) {
  const length = basicInfoRows.value.length;
  return index >= length - (length % 2 === 0 ? 2 : 1);
}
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
            <Badge
              class="h-6 max-w-full rounded-lg px-2 leading-5"
              v-for="item in row.items"
              :key="item.key"
              :class="item.variant === 'default' ? '' : undefined"
              :title="item.label"
              :variant="item.variant">
              <span class="truncate">{{ item.label }}</span>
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
