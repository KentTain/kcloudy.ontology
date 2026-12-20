<script lang="ts" setup>
/**
 * 指标健康度 Tab（OM GET /metrics/{id}/observability 对齐渲染）：
 * 健康带（Healthy≥90/AtRisk≥75/Degraded/Unknown）+ 评分 + 维度分 + 未决事件 + 源覆盖 + 逐资产明细。
 */
import { Loader2Icon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { type Metric, type MetricObservabilityResponse, metadataClient } from "@/ontology/api/om";

const REASON_LABELS: Record<string, string> = {
  AtRisk: "存在风险",
  Degraded: "已降级",
  Healthy: "健康",
  NoLinkedAssets: "未挂接资产",
  NoTerminalResults: "上游无终态测试结果",
  NoUpstreamTables: "无直连上游数据表",
  PartialDetails: "部分明细受限",
  Unknown: "暂无评估数据",
};

const HEALTH_BADGE_VARIANTS: Record<string, "default" | "destructive" | "secondary" | "outline"> = {
  AtRisk: "secondary",
  Degraded: "destructive",
  Healthy: "default",
  Unknown: "outline",
};

const props = defineProps<{
  metric: Metric;
}>();

const loading = ref(false);
const rollup = ref<MetricObservabilityResponse>();

const score = computed(() => rollup.value?.score);
const scorePercent = computed(() =>
  typeof score.value === "number" ? Math.round(score.value * 10) / 10 : 0
);

watch(
  () => props.metric.id,
  () => {
    void loadObservability();
  },
  { immediate: true }
);

async function loadObservability() {
  if (!props.metric.id) {
    return;
  }
  loading.value = true;
  rollup.value = undefined;
  try {
    rollup.value = await metadataClient.api.metrics.getMetricObservability(props.metric.id);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "健康度数据加载失败");
  } finally {
    loading.value = false;
  }
}

function reasonLabel(reasonCode?: string) {
  return REASON_LABELS[reasonCode ?? ""] ?? reasonCode ?? "-";
}

function healthLabel(health?: string) {
  return REASON_LABELS[health ?? ""] ?? health ?? "-";
}

function assetDisplayName(ref?: {
  displayName?: string | null;
  fullyQualifiedName: string;
  name: string;
}) {
  return ref?.displayName?.trim() || ref?.name || ref?.fullyQualifiedName || "-";
}
</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col gap-4">
    <div class="flex min-h-40 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div
      class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground"
      v-else-if="!rollup">
      暂无健康度数据。
    </div>

    <template v-else>
      <div class="flex flex-wrap items-center gap-4 rounded-lg border p-4" data-testid="metric-health-summary">
        <div class="flex flex-col gap-1">
          <span class="text-sm text-muted-foreground">健康带</span>
          <Badge :variant="HEALTH_BADGE_VARIANTS[rollup.health] ?? 'outline'" class="w-fit text-sm" data-testid="metric-health-band">
            {{ healthLabel(rollup.health) }}
          </Badge>
        </div>
        <div class="flex min-w-40 flex-col gap-1" v-if="typeof score === 'number'">
          <span class="text-sm text-muted-foreground">评分</span>
          <div class="flex items-center gap-2">
            <Progress class="w-40" :model-value="scorePercent" />
            <span class="text-sm font-medium" data-testid="metric-health-score">{{ scorePercent }}</span>
          </div>
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-sm text-muted-foreground">原因</span>
          <span class="text-sm">{{ reasonLabel(rollup.reasonCode) }}</span>
        </div>
        <div class="flex flex-col gap-1" v-if="rollup.sourceCoverage">
          <span class="text-sm text-muted-foreground">上游覆盖</span>
          <span class="text-sm">
            {{ rollup.sourceCoverage.testedTables }}/{{ rollup.sourceCoverage.upstreamTables }} 张表有测试
            （{{ Math.round(rollup.sourceCoverage.coveragePercent) }}%）
          </span>
        </div>
        <Button class="ml-auto" size="sm" variant="outline" @click="loadObservability">刷新</Button>
      </div>

      <div class="flex flex-wrap gap-3" v-if="rollup.statusCounts" data-testid="metric-health-status-counts">
        <div class="flex min-w-24 flex-col gap-1 rounded-lg border px-3 py-2">
          <span class="text-xs text-muted-foreground">通过</span>
          <span class="text-lg font-medium">{{ rollup.statusCounts.passed }}</span>
        </div>
        <div class="flex min-w-24 flex-col gap-1 rounded-lg border px-3 py-2">
          <span class="text-xs text-muted-foreground">失败</span>
          <span class="text-lg font-medium">{{ rollup.statusCounts.failed }}</span>
        </div>
        <div class="flex min-w-24 flex-col gap-1 rounded-lg border px-3 py-2">
          <span class="text-xs text-muted-foreground">中止</span>
          <span class="text-lg font-medium">{{ rollup.statusCounts.aborted }}</span>
        </div>
        <div class="flex min-w-24 flex-col gap-1 rounded-lg border px-3 py-2">
          <span class="text-xs text-muted-foreground">排队中</span>
          <span class="text-lg font-medium">{{ rollup.statusCounts.queued }}</span>
        </div>
        <div class="flex min-w-24 flex-col gap-1 rounded-lg border px-3 py-2">
          <span class="text-xs text-muted-foreground">未执行</span>
          <span class="text-lg font-medium">{{ rollup.statusCounts.missing }}</span>
        </div>
      </div>

      <div class="flex flex-col gap-2" v-if="rollup.dimensions?.length">
        <h3 class="text-sm font-medium">维度得分</h3>
        <div class="overflow-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>维度</TableHead>
                <TableHead>得分</TableHead>
                <TableHead>通过 / 失败 / 中止</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow v-for="dimension in rollup.dimensions" :key="dimension.dimension">
                <TableCell>{{ dimension.dimension }}</TableCell>
                <TableCell>{{ Math.round(dimension.score * 10) / 10 }}</TableCell>
                <TableCell>{{ dimension.passed }} / {{ dimension.failed }} / {{ dimension.aborted }}</TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </div>
      </div>

      <div class="flex flex-col gap-2" v-if="rollup.incidents?.length">
        <h3 class="text-sm font-medium">未决事件（{{ rollup.incidents.length }}）</h3>
        <div class="overflow-auto rounded-lg border">
          <Table data-testid="metric-health-incidents">
            <TableHeader>
              <TableRow>
                <TableHead>测试用例</TableHead>
                <TableHead>资产</TableHead>
                <TableHead>状态</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow v-for="incident in rollup.incidents" :key="incident.id">
                <TableCell>{{ incident.testCase.fullyQualifiedName }}</TableCell>
                <TableCell>{{ assetDisplayName(incident.asset) }}</TableCell>
                <TableCell>
                  <Badge variant="destructive">{{ incident.status }}</Badge>
                </TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </div>
      </div>

      <div class="flex flex-col gap-2" v-if="rollup.assets?.length">
        <h3 class="text-sm font-medium">逐资产健康明细</h3>
        <div class="overflow-auto rounded-lg border">
          <Table data-testid="metric-health-assets">
            <TableHeader>
              <TableRow>
                <TableHead>资产</TableHead>
                <TableHead>健康带</TableHead>
                <TableHead>得分</TableHead>
                <TableHead>通过 / 失败 / 中止</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow v-for="asset in rollup.assets" :key="asset.asset.id || asset.asset.fullyQualifiedName">
                <TableCell>
                  <div class="flex flex-col">
                    <span class="font-medium">{{ assetDisplayName(asset.asset) }}</span>
                    <span class="text-xs text-muted-foreground">{{ asset.asset.fullyQualifiedName }}</span>
                  </div>
                </TableCell>
                <TableCell>
                  <Badge :variant="HEALTH_BADGE_VARIANTS[asset.health] ?? 'outline'">{{ healthLabel(asset.health) }}</Badge>
                </TableCell>
                <TableCell>{{ typeof asset.score === "number" ? Math.round(asset.score * 10) / 10 : "-" }}</TableCell>
                <TableCell>{{ asset.passed }} / {{ asset.failed }} / {{ asset.aborted }}</TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </div>
      </div>
    </template>
  </div>
</template>
