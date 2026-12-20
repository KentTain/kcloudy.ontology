<script lang="ts" setup>
import { computed } from "vue";
import { Badge, type BadgeVariants } from "@/components/ui/badge";
import type { DataProduct, EntityReference, TagLabel } from "@/ontology/api/om";
import {
  dataProductDisplayName,
  formatDataProductDate,
  getDataProductCertificationTag,
  getDataProductClassificationTags,
  getTierTag,
  referenceDisplayName,
  splitDataProductTags,
  stripHtml,
  tagDisplayName,
} from "./data-product-detail-types";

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
  dataProduct: DataProduct;
}>();

const tags = computed(() => splitDataProductTags(props.dataProduct.tags));
const tierTag = computed(() => getTierTag(props.dataProduct.tags));
const certificationTag = computed(() => getDataProductCertificationTag(props.dataProduct));
const description = computed(() => stripHtml(props.dataProduct.description));
const classificationTags = computed(() => getDataProductClassificationTags(props.dataProduct.tags));

const rows = computed<InfoRow[]>(() => [
  {
    items: referenceBadgeItems(props.dataProduct.domains),
    key: "domains",
    label: "域",
  },
  {
    items: referenceBadgeItems(props.dataProduct.owners),
    key: "owners",
    label: "所有者",
  },
  {
    items: tierTag.value
      ? [
          {
            key: tierTag.value.tagFQN,
            label: tagDisplayName(tierTag.value),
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
            key: certificationTag.value.tagFQN,
            label: tagDisplayName(certificationTag.value),
            variant: "default",
          },
        ]
      : [],
    key: "certification",
    label: "认证",
  },
  {
    items: referenceBadgeItems(props.dataProduct.experts),
    key: "experts",
    label: "专家",
  },
  {
    items: tagBadgeItems(classificationTags.value, "outline"),
    key: "tags",
    label: "标签",
  },
  {
    items: tagBadgeItems(tags.value.glossaryTerms, "secondary"),
    key: "glossaryTerms",
    label: "术语",
  },
  {
    key: "lifecycleStage",
    label: "生命周期",
    value: props.dataProduct.lifecycleStage || "-",
  },
  {
    key: "entityStatus",
    label: "实体状态",
    value: props.dataProduct.entityStatus || "-",
  },
  {
    key: "updatedAt",
    label: "更新时间",
    value: formatDataProductDate(props.dataProduct.updatedAt),
  },
  {
    key: "updatedBy",
    label: "更新人",
    value: props.dataProduct.updatedBy || "-",
  },
  {
    key: "version",
    label: "版本",
    value: props.dataProduct.version ? String(props.dataProduct.version) : "-",
  },
  {
    key: "description",
    label: "描述",
    multiline: true,
    value: description.value || "-",
  },
]);

function referenceBadgeItems(references: EntityReference[] = []): BadgeItem[] {
  return references.map((reference) => ({
    key:
      reference.id ||
      reference.fullyQualifiedName ||
      reference.name ||
      referenceDisplayName(reference),
    label: referenceDisplayName(reference),
    variant: "secondary",
  }));
}

function tagBadgeItems(values: TagLabel[] = [], variant: BadgeVariant): BadgeItem[] {
  return values.map((tag) => ({
    key: tag.tagFQN,
    label: tagDisplayName(tag),
    variant,
  }));
}

function isLastGridRow(index: number) {
  return index >= rows.value.length - (rows.value.length % 2 === 0 ? 2 : 1);
}

void [Badge, dataProductDisplayName, isLastGridRow, rows];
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
          v-for="(row, index) in rows"
          :key="row.key"
          :class="[
            isLastGridRow(index) ? '' : 'border-b',
            row.multiline ? 'md:col-span-2' : 'md:odd:border-r',
          ]">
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
