<script lang="ts" setup>
import { computed } from "vue";
import { RouterLink } from "vue-router";
import { Badge, type BadgeVariants } from "@/components/ui/badge";
import type { EntityReference, Metric, TagLabel, UnitOfMeasurement } from "@/ontology/api/om";
import {
  getMetricGranularityLabel,
  getMetricTypeLabel,
  getUnitOfMeasurementLabel,
} from "@/ontology/components/om/governance/metrics/metric-options";
import {
  formatDateTime,
  getMetricCertificationTag,
  getMetricClassificationTags,
  getMetricGlossaryTerms,
  getTierTag,
  metricDetailPath,
  referenceDisplayName,
  stripHtml,
  tagLabel,
} from "./metric-detail-types";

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
  metric: Metric;
}>();

const description = computed(() => stripHtml(props.metric.description));
const tierTag = computed(() => getTierTag(props.metric.tags));
const certificationTag = computed(() => getMetricCertificationTag(props.metric));
const classificationTags = computed(() => getMetricClassificationTags(props.metric.tags));
const glossaryTerms = computed(() => getMetricGlossaryTerms(props.metric.tags));
const unitLabel = computed(() => {
  const unit = props.metric.unitOfMeasurement as unknown;
  // 存量数据存在对象形态（如 {"name":"percent","type":"customUnit"}）——取 name/displayName 兜底，
  // 避免概览直出原始 JSON
  if (unit && typeof unit === "object") {
    const record = unit as { displayName?: string; name?: string };
    return record.displayName || record.name || "其他";
  }
  if (unit === "OTHER") {
    return props.metric.customUnitOfMeasurement || "其他";
  }
  return unit ? getUnitOfMeasurementLabel(unit as UnitOfMeasurement) : "-";
});

const basicInfoRows = computed<BasicInfoRow[]>(() => [
  {
    items: referenceBadgeItems(props.metric.domains),
    key: "domains",
    label: "域",
  },
  {
    items: referenceBadgeItems(props.metric.owners),
    key: "owners",
    label: "所有者",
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
    key: "metricType",
    label: "指标类型",
    value: props.metric.metricType ? getMetricTypeLabel(props.metric.metricType) : "-",
  },
  {
    key: "unitOfMeasurement",
    label: "计量单位",
    value: unitLabel.value,
  },
  {
    key: "granularity",
    label: "粒度",
    value: props.metric.granularity ? getMetricGranularityLabel(props.metric.granularity) : "-",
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
    items: tagBadgeItems(classificationTags.value),
    key: "tags",
    label: "标签",
  },
  {
    items: tagBadgeItems(glossaryTerms.value),
    key: "glossaryTerms",
    label: "术语",
  },
  {
    items: referenceBadgeItems(props.metric.relatedMetrics, true),
    key: "relatedMetrics",
    label: "相关指标",
  },
  {
    items: referenceBadgeItems(props.metric.dataProducts),
    key: "dataProducts",
    label: "数据产品",
  },
  {
    key: "updatedAt",
    label: "更新时间",
    value: formatDateTime(props.metric.updatedAt),
  },
  { key: "updatedBy", label: "更新人", value: props.metric.updatedBy || "-" },
  {
    items: [
      {
        key: props.metric.deleted ? "deleted" : "active",
        label: props.metric.deleted ? "已删除" : "生效中",
        variant: props.metric.deleted ? "secondary" : "default",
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

function referenceBadgeItems(values?: EntityReference[], linkMetrics = false) {
  return (values ?? []).map((item) => ({
    key: item.id || item.fullyQualifiedName || item.name || referenceDisplayName(item),
    label: referenceDisplayName(item),
    to:
      linkMetrics && (item.fullyQualifiedName || item.name)
        ? metricDetailPath(item as Metric)
        : undefined,
    variant: "secondary" as const,
  }));
}

function tagBadgeItems(tags?: TagLabel[]) {
  return (tags ?? []).map((tag) => ({
    key: tag.tagFQN || tag.name || tag.displayName || "-",
    label: tagLabel(tag),
    variant: "outline" as const,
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
