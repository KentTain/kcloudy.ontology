<script lang="ts" setup>
import {
  CircleGaugeIcon,
  MessageSquareTextIcon,
  MoreHorizontalIcon,
  SquarePenIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed } from "vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { Metric } from "@/ontology/api/om";
import {
  getMetricGranularityLabel,
  getMetricTypeLabel,
} from "@/ontology/components/om/governance/metrics/metric-options";
import type { MetricDetailPermissions } from "./metric-detail-types";
import {
  getMetricCertificationTag,
  getTierTag,
  metricDisplayName,
  metricFqn,
  referenceDisplayName,
  tagLabel,
} from "./metric-detail-types";

const props = defineProps<{
  metric: Metric;
  permissions: MetricDetailPermissions;
}>();

defineEmits<{
  announcement: [];
  delete: [];
  edit: [];
}>();

const title = computed(() => metricDisplayName(props.metric));
const fqn = computed(() => metricFqn(props.metric));
const tierLabel = computed(() => {
  const tag = getTierTag(props.metric.tags);
  return tag ? tagLabel(tag) : "";
});
const certificationLabel = computed(() => {
  const tag = getMetricCertificationTag(props.metric);
  return tag ? tagLabel(tag) : "";
});
const ownerSummary = computed(() => {
  const owners = props.metric.owners ?? [];
  return owners.length ? owners.map(referenceDisplayName).join("、") : "";
});
const canEdit = computed(() => props.permissions.EditAll && !props.metric.deleted);
const canAnnouncement = computed(
  () => props.permissions.ViewAll && !props.metric.deleted && Boolean(fqn.value)
);
const canDelete = computed(
  () => props.permissions.Delete && !props.metric.deleted && Boolean(props.metric.id)
);
const subtitleParts = computed(() =>
  [
    fqn.value,
    props.metric.metricType ? getMetricTypeLabel(props.metric.metricType) : "",
    props.metric.granularity ? getMetricGranularityLabel(props.metric.granularity) : "",
    props.metric.version ? `v${props.metric.version}` : "",
  ].filter(Boolean)
);
</script>

<template>
  <header class="shrink-0 space-y-4">
    <div class="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
      <div class="flex min-w-0 items-start gap-3">
        <div class="flex size-12 shrink-0 items-center justify-center rounded-lg border bg-background text-primary">
          <CircleGaugeIcon class="size-6" />
        </div>
        <div class="min-w-0 space-y-2">
          <div class="flex min-w-0 flex-wrap items-center gap-2">
            <h1 class="truncate text-xl font-semibold tracking-normal" :title="title">{{ title }}</h1>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary" v-if="metric.deleted">已删除</Badge>
            <Badge class="h-6 rounded-lg px-2 leading-5" v-if="!metric.deleted">生效中</Badge>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline" v-if="tierLabel">{{ tierLabel }}</Badge>
            <Badge class="h-6 rounded-lg border-transparent bg-emerald-600 px-2 leading-5 text-white" variant="outline" v-if="certificationLabel">
              {{ certificationLabel }}
            </Badge>
          </div>
          <p class="break-all text-xs text-muted-foreground">
            {{ subtitleParts.join(" · ") || "metric" }}
          </p>
          <p class="truncate text-xs text-muted-foreground" v-if="ownerSummary" :title="ownerSummary">所有者：{{ ownerSummary }}</p>
        </div>
      </div>

      <div class="flex shrink-0 flex-wrap items-center gap-2">
        <Button type="button" variant="default" :disabled="!canEdit" @click="$emit('edit')">
          <SquarePenIcon class="size-4" />
          编辑
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button size="icon" type="button" variant="outline">
              <MoreHorizontalIcon class="size-4" />
              <span class="sr-only">更多操作</span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" class="w-44">
            <DropdownMenuItem :disabled="!canAnnouncement" @click="$emit('announcement')">
              <MessageSquareTextIcon class="mr-2 size-4" />
              公告
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem class="text-destructive" :disabled="!canDelete" @click="$emit('delete')">
              <Trash2Icon class="mr-2 size-4" />
              删除
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  </header>
</template>
