<script lang="ts" setup>
/**
 * 资产详情指标区块（appliedTo 资产侧反查）：
 * GET /metrics/byAsset/{collection}/{ref} —— 展示挂接到当前资产的治理指标清单，
 * 逐条链接指标详情页。可挂任意资产类型详情面板（tables/topics/...）。
 */
import { Loader2Icon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { type MetricEntityRef, metadataClient } from "@/ontology/api/om";
import { metricDetailPath, metricDisplayName } from "./metric-details/metric-detail-types";

const props = defineProps<{
  assetRef: string;
  collection: string;
}>();

const loading = ref(false);
const metrics = ref<MetricEntityRef[]>([]);

const hasRef = computed(() => Boolean(props.assetRef));

watch(
  () => [props.collection, props.assetRef] as const,
  () => {
    void loadMetrics();
  },
  { immediate: true }
);

async function loadMetrics() {
  if (!hasRef.value) {
    metrics.value = [];
    return;
  }
  loading.value = true;
  try {
    const response = await metadataClient.api.metrics.listMetricsByAsset(
      props.collection,
      props.assetRef
    );
    metrics.value = response.data ?? [];
  } catch {
    metrics.value = [];
  } finally {
    loading.value = false;
  }
}

function refDisplayName(ref: MetricEntityRef) {
  return metricDisplayName({
    displayName: ref.displayName ?? undefined,
    fullyQualifiedName: ref.fullyQualifiedName,
    name: ref.name,
  });
}
</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col gap-3" data-testid="asset-metrics-block">
    <div class="flex items-center justify-between">
      <span class="text-sm text-muted-foreground">挂接该资产的治理指标（appliedTo 反查）</span>
      <Button size="sm" variant="ghost" @click="loadMetrics">刷新</Button>
    </div>

    <div class="flex min-h-20 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-5 animate-spin text-muted-foreground" />
    </div>

    <div
      class="flex min-h-20 items-center justify-center rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground"
      v-else-if="!metrics.length">
      暂无挂接该资产的治理指标。
    </div>

    <div class="overflow-auto rounded-lg border" v-else>
      <Table data-testid="asset-metrics-table">
        <TableHeader>
          <TableRow>
            <TableHead>指标</TableHead>
            <TableHead>全限定名</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="metricRef in metrics" :key="metricRef.id || metricRef.fullyQualifiedName">
            <TableCell>
              <Badge variant="outline" class="mr-2">指标</Badge>
              <span class="font-medium">{{ refDisplayName(metricRef) }}</span>
            </TableCell>
            <TableCell>
              <a class="text-primary hover:underline" :href="metricDetailPath(metricRef)">
                {{ metricRef.fullyQualifiedName }}
              </a>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </div>
  </div>
</template>
