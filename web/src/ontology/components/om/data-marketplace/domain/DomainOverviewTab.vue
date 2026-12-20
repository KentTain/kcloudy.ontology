<script lang="ts" setup>
import { computed } from "vue";
import { Badge, type BadgeVariants } from "@/components/ui/badge";
import type { Domain, EntityReference, TagLabel } from "@/ontology/api/om";
import {
  domainDisplayName,
  domainFqn,
  domainTypeLabel,
  entityDisplayName,
  formatMetadataTime,
  splitDomainTags,
  tagDisplayName,
} from "./domain-utils";

type BadgeVariant = NonNullable<BadgeVariants["variant"]>;

interface DisplayItem {
  key: string;
  label: string;
  variant: BadgeVariant;
}

interface OverviewRow {
  items?: DisplayItem[];
  key: string;
  label: string;
  multiline?: boolean;
  value?: string;
}

const props = defineProps<{
  domain: Domain;
  mode?: "split" | "standalone";
}>();

const description = computed(() => stripHtml(props.domain.description));
const rows = computed<OverviewRow[]>(() => [
  { key: "name", label: "名称", value: domainDisplayName(props.domain) },
  { key: "fqn", label: "FQN", value: domainFqn(props.domain) || "--" },
  {
    items: [
      {
        key: props.domain.domainType || "unknown",
        label: domainTypeLabel(props.domain.domainType),
        variant: "outline",
      },
    ],
    key: "domainType",
    label: "域类型",
  },
  {
    items: props.domain.parent ? referenceItems([props.domain.parent]) : [],
    key: "parent",
    label: "父域",
  },
  {
    items: referenceItems(
      props.domain.owners?.length
        ? props.domain.owners
        : props.domain.owner
          ? [props.domain.owner]
          : []
    ),
    key: "owners",
    label: "所有者",
  },
  { items: referenceItems(props.domain.experts), key: "experts", label: "专家" },
  {
    items: tagItems(splitDomainTags(props.domain.tags).classificationTags, "outline"),
    key: "tags",
    label: "标签",
  },
  {
    items: tagItems(splitDomainTags(props.domain.tags).glossaryTerms, "secondary"),
    key: "glossaryTerms",
    label: "术语",
  },
  {
    key: "childrenCount",
    label: "子域数量",
    value: String(props.domain.childrenCount ?? props.domain.children?.length ?? 0),
  },
  { key: "updatedBy", label: "更新人", value: props.domain.updatedBy || "--" },
  { key: "updatedAt", label: "更新时间", value: formatMetadataTime(props.domain.updatedAt) },
  {
    items: [
      {
        key: props.domain.deleted ? "deleted" : "active",
        label: props.domain.deleted ? "已删除" : "生效中",
        variant: props.domain.deleted ? "secondary" : "default",
      },
    ],
    key: "status",
    label: "状态",
  },
  { key: "description", label: "描述", multiline: true, value: description.value || "暂无描述" },
]);
const rootClass = computed(() => [
  "h-full overflow-auto pb-4",
  props.mode === "standalone" ? "px-0" : "px-4",
]);

function referenceItems(values?: EntityReference[]): DisplayItem[] {
  return (values ?? []).map((value) => ({
    key: value.id || value.fullyQualifiedName || value.name || entityDisplayName(value),
    label: entityDisplayName(value),
    variant: "secondary",
  }));
}

function tagItems(values: TagLabel[], variant: BadgeVariant): DisplayItem[] {
  return values.map((value) => ({
    key: value.tagFQN || value.name || tagDisplayName(value),
    label: tagDisplayName(value),
    variant,
  }));
}

function stripHtml(value?: string) {
  return (
    value
      ?.replace(/<[^>]*>/g, " ")
      .replace(/\s+/g, " ")
      .trim() ?? ""
  );
}

function isLastGridRow(index: number) {
  const length = rows.value.length;
  return index >= length - (length % 2 === 0 ? 2 : 1);
}
</script>

<template>
  <section v-if="domain" :class="rootClass">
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
          <p class="shrink-0 text-[13px] font-medium text-muted-foreground">{{ row.label }}:</p>
          <div class="flex min-w-0 flex-1 flex-wrap justify-end gap-1.5" v-if="row.items">
            <Badge class="h-6 max-w-full rounded-lg px-2 leading-5" v-for="item in row.items" :key="item.key" :title="item.label" :variant="item.variant">
              <span class="truncate">{{ item.label }}</span>
            </Badge>
            <span class="text-sm text-muted-foreground" v-if="row.items.length === 0">--</span>
          </div>
          <p
            class="min-w-0 flex-1 text-right text-sm leading-6"
            v-else
            :class="row.multiline ? 'whitespace-pre-wrap wrap-break-word text-left text-foreground' : 'truncate font-medium'"
            :title="row.value">
            {{ row.value || "--" }}
          </p>
        </div>
      </div>
    </div>
  </section>
</template>
