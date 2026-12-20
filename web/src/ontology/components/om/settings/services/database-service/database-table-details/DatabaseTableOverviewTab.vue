<script lang="ts" setup>
import { computed } from "vue";
import { Badge, type BadgeVariants } from "@/components/ui/badge";
import type { TableDetailEntity } from "@/ontology/api/om";
import {
  getClassificationTags,
  getGlossaryTags,
  getTableCertificationTag,
  getTierTag,
  stripHtml,
  tableDisplayName,
  tagLabel,
} from "./database-table-detail-types";

type BadgeVariant = NonNullable<BadgeVariants["variant"]>;

interface BadgeItem {
  key: string;
  label: string;
  variant: BadgeVariant;
}

interface InfoRow {
  items?: BadgeItem[];
  key: string;
  label: string;
  multiline?: boolean;
  value?: string;
}

const props = defineProps<{
  table: TableDetailEntity;
}>();

const description = computed(() => stripHtml(props.table.description));
const tierTag = computed(() => getTierTag(props.table.tags));
const certificationTag = computed(() => getTableCertificationTag(props.table));
const normalTags = computed(() => getClassificationTags(props.table));
const glossaryTags = computed(() => getGlossaryTags(props.table));
computed(() => countColumns(props.table.columns));
computed(() => props.table.tableConstraints?.length ?? 0);
computed(() => Boolean(props.table.schemaDefinition?.trim()));
computed(() =>
  Boolean(
    props.table.dataModel?.sql?.trim() ||
      props.table.dataModel?.rawSql?.trim() ||
      props.table.dataModel?.path?.trim() ||
      props.table.dataModel?.dbtSourceProject?.trim()
  )
);

const basicInfoRows = computed<InfoRow[]>(() => [
  {
    key: "fqn",
    label: "FQN",
    value: props.table.fullyQualifiedName || props.table.name,
  },
  {
    key: "tableType",
    label: "表类型",
    value: props.table.tableType || "-",
  },
  {
    key: "serviceType",
    label: "服务类型",
    value: props.table.serviceType || "-",
  },
  {
    key: "service",
    label: "服务",
    value: tableDisplayName(props.table.service),
  },
  {
    key: "database",
    label: "数据库",
    value: tableDisplayName(props.table.database),
  },
  {
    key: "databaseSchema",
    label: "数据库结构",
    value: tableDisplayName(props.table.databaseSchema),
  },
  {
    items: referenceBadgeItems(props.table.owners),
    key: "owners",
    label: "所有者",
  },
  {
    items: referenceBadgeItems(props.table.domains),
    key: "domains",
    label: "域",
  },
  {
    items: referenceBadgeItems(props.table.dataProducts),
    key: "dataProducts",
    label: "数据产品",
  },
  {
    items: tagBadgeItems(normalTags.value).map((item) => ({
      key: item.key,
      label: item.label,
      variant: "outline",
    })),
    key: "tags",
    label: "标签",
  },
  {
    items: tagBadgeItems(glossaryTags.value).map((item) => ({
      key: item.key,
      label: item.label,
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

  {
    key: "usage",
    label: "使用率",
    value: props.table.usageSummary?.weeklyStats?.percentileRank
      ? `${Math.round(props.table.usageSummary.weeklyStats.percentileRank)}%`
      : "-",
  },
  {
    key: "retention",
    label: "保留期",
    value: props.table.retentionPeriod || "-",
  },
  {
    items: [
      {
        key: props.table.deleted ? "deleted" : "active",
        label: props.table.deleted ? "已删除" : "生效中",
        variant: props.table.deleted ? "secondary" : "default",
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
    fullyQualifiedName?: string;
    id?: string;
    name?: string;
  }>
): BadgeItem[] {
  return (values ?? []).map((item) => ({
    key: item.id || item.fullyQualifiedName || item.name || tableDisplayName(item),
    label: tableDisplayName(item),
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

function countColumns(columns?: TableDetailEntity["columns"]): number {
  if (!columns?.length) {
    return 0;
  }
  return columns.reduce((total, column) => total + 1 + countColumns(column.children), 0);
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
          :class="[isLastBasicInfoGridRow(index) ? '' : 'border-b', row.multiline ? 'md:col-span-2' : 'md:odd:border-r']">
          <p class="shrink-0 truncate text-[13px] font-medium text-muted-foreground">{{ row.label }}:</p>
          <div class="flex min-w-0 flex-1 flex-wrap justify-end gap-1.5" v-if="row.items">
            <Badge class="h-6 max-w-full rounded-lg px-2 leading-5" v-for="item in row.items" :key="item.key" :title="item.label" :variant="item.variant">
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
