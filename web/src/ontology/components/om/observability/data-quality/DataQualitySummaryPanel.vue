<script lang="ts" setup>
import { ClipboardCheckIcon, DatabaseIcon, HeartPulseIcon } from "lucide-vue-next";

import type { TestSummary } from "@/ontology/api/om";
import DataQualityChartCard from "./DataQualityChartCard.vue";
import { successPercent } from "./data-quality-utils";

defineProps<{
  loading?: boolean;
  variant?: "dashboard" | "summary";
  summary: TestSummary;
}>();
</script>

<template>
  <div class="grid min-w-0 gap-4 md:grid-cols-3">
    <template v-if="variant === 'dashboard'">
      <DataQualityChartCard
        center-label="数据表"
        label="数据资产覆盖范围"
        :segments="[
          { class: 'covered' , label: '覆盖', value: summary.totalDQEntities, },
          { class: 'notCovered' , label: '不涵盖', value: Math.max(summary.totalEntityCount - summary.totalDQEntities, 0), },
        ]"
        :total="summary.totalEntityCount"
        :value="loading ? '...' : summary.totalEntityCount">
        <template #icon>
          <DatabaseIcon class="size-4" />
        </template>
      </DataQualityChartCard>
      <DataQualityChartCard
        center-label="实体"
        label="健康的数据资产"
        :segments="[
          { class: 'healthy' , label: '健康', value: summary.healthy, },
          { class: 'failed' , label: '不良', value: summary.unhealthy, },
        ]"
        :total="summary.totalDQEntities"
        :value="loading ? '...' : summary.totalDQEntities">
        <template #icon>
          <HeartPulseIcon class="size-4" />
        </template>
      </DataQualityChartCard>
      <DataQualityChartCard
        center-label="测试"
        label="检查项结果"
        :segments="[
          { class: 'success' , label: '成功', value: summary.success, },
          { class: 'failed' , label: '失败', value: summary.failed, },
          { class: 'aborted' , label: '已中止', value: summary.aborted, },
        ]"
        :total="summary.total"
        :value="loading ? '...' : summary.total">
        <template #icon>
          <ClipboardCheckIcon class="size-4" />
        </template>
      </DataQualityChartCard>
    </template>

    <template v-else>
      <DataQualityChartCard
        label="测试总数"
        :segments="[
          { class: 'success' , label: '成功', value: summary.success, },
          { class: 'failed' , label: '失败', value: summary.failed, },
          { class: 'aborted' , label: '已中止', value: summary.aborted, },
        ]"
        :total="summary.total"
        :value="loading ? '...' : summary.total">
        <template #icon>
          <ClipboardCheckIcon class="size-4" />
        </template>
      </DataQualityChartCard>
      <DataQualityChartCard
        label="健康的数据资产"
        :segments="[
          { class: 'healthy' , label: '健康', value: summary.healthy, },
          { class: 'unhealthy' , label: '不健康', value: summary.unhealthy, },
        ]"
        :total="summary.totalDQEntities"
        :value="loading ? '...' : `${successPercent({ success: summary.healthy, total: summary.totalDQEntities })}%`">
        <template #icon>
          <HeartPulseIcon class="size-4" />
        </template>
      </DataQualityChartCard>
      <DataQualityChartCard
        label="数据资产覆盖范围"
        :segments="[
          { class: 'covered' , label: '已覆盖', value: summary.totalDQEntities, },
          { class: 'uncovered' , label: '未覆盖', value: Math.max(summary.totalEntityCount - summary.totalDQEntities, 0), },
        ]"
        :total="summary.totalEntityCount"
        :value="loading ? '...' : `${successPercent({ success: summary.totalDQEntities, total: summary.totalEntityCount })}%`">
        <template #icon>
          <DatabaseIcon class="size-4" />
        </template>
      </DataQualityChartCard>
    </template>
  </div>
</template>
