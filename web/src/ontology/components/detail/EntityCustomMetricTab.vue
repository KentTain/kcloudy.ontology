<script setup lang="ts">
/**
 * 自定义指标 tab（table 专属）：payload.customMetrics 展示 +
 * 表级/列级 upsert 与删除（同名同列幂等替换）。
 */

import { Plus, Trash2 } from "@lucide/vue";
import { computed, ref } from "vue";

import { Button, Input, Select } from "@/components";
import {
  confirmAction,
  getErrorMessage,
  notifyError,
  notifySuccess,
} from "@/framework/utils/feedback";
import {
  deleteTableCustomMetric,
  putTableCustomMetric,
} from "@/ontology/api/shared/entityDataPlane";
import type { OmEntityDetail } from "@/ontology/api/shared/entityEngine";

const props = defineProps<{
  collection: string;
  entityType: string;
  entity: OmEntityDetail;
}>();

const emit = defineEmits<{ refresh: [] }>();

interface CustomMetric {
  name: string;
  columnName?: string | null;
  metricType?: string;
  expression?: string;
  [key: string]: unknown;
}

const metrics = computed<CustomMetric[]>(
  () => (props.entity.customMetrics as CustomMetric[] | undefined) ?? []
);

const formOpen = ref(false);
const saving = ref(false);
const form = ref<{
  name: string;
  columnName: string | null;
  metricType: string;
  expression: string;
}>({
  name: "",
  columnName: null,
  metricType: "AVERAGE",
  expression: "",
});

/** 绑定列下拉（C8 6.3）：options=entity.columns，空值=表级 */
const columnOptions = computed(() =>
  ((props.entity.columns as { name: string }[] | undefined) ?? []).map((column) => ({
    label: column.name,
    value: column.name,
  }))
);

const METRIC_TYPES = ["AVERAGE", "COUNT", "COUNT_DISTINCT", "MAX", "MIN", "SUM", "CUSTOM"];

async function saveMetric() {
  const name = form.value.name.trim();
  if (!name) {
    notifyError("指标名称为必填");
    return;
  }
  saving.value = true;
  try {
    await putTableCustomMetric(props.entity.id, {
      name,
      columnName: form.value.columnName || null,
      metricType: form.value.metricType,
      expression: form.value.expression.trim() || null,
    });
    notifySuccess(`指标已保存: ${name}`);
    formOpen.value = false;
    form.value = { name: "", columnName: null, metricType: "AVERAGE", expression: "" };
    emit("refresh");
  } catch (error) {
    notifyError(getErrorMessage(error, "保存失败"));
  } finally {
    saving.value = false;
  }
}

async function removeMetric(metric: CustomMetric) {
  if (
    !(await confirmAction({ title: "删除指标", description: `确定删除指标「${metric.name}」？` }))
  ) {
    return;
  }
  try {
    await deleteTableCustomMetric(props.entity.id, metric.name, metric.columnName || undefined);
    notifySuccess(`指标已删除: ${metric.name}`);
    emit("refresh");
  } catch (error) {
    notifyError(getErrorMessage(error, "删除失败"));
  }
}
</script>

<template>
  <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="custom-metric-tab">
    <div class="flex items-center justify-between border-b px-5 py-3">
      <span class="text-sm font-medium">自定义指标</span>
      <Button variant="outline" size="sm" data-testid="add-custom-metric" @click="formOpen = !formOpen">
        <Plus class="mr-1 h-4 w-4" /> 新建指标
      </Button>
    </div>

    <div v-if="formOpen" class="space-y-3 border-b px-5 py-4" data-testid="custom-metric-form">
      <div class="grid grid-cols-2 gap-2">
        <div>
          <label class="mb-1 block text-xs font-medium">名称 *</label>
          <Input v-model="form.name" placeholder="如 avg_order_amount" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">绑定列（清空为表级）</label>
          <Select
            v-model="form.columnName"
            :options="columnOptions"
            placeholder="表级（不绑定列）"
            clearable
            searchable
            data-testid="metric-column-select"
          />
        </div>
      </div>
      <div class="grid grid-cols-2 gap-2">
        <div>
          <label class="mb-1 block text-xs font-medium">类型</label>
          <Select v-model="form.metricType" :options="METRIC_TYPES.map((item) => ({ label: item, value: item }))" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">表达式</label>
          <Input v-model="form.expression" placeholder="SELECT AVG(order_amount) …" />
        </div>
      </div>
      <div class="flex justify-end gap-2">
        <Button variant="ghost" size="sm" @click="formOpen = false">取消</Button>
        <Button size="sm" :disabled="saving" data-testid="save-custom-metric" @click="saveMetric">
          保存
        </Button>
      </div>
    </div>

    <ul v-if="metrics.length" class="divide-y px-5 py-2" data-testid="custom-metric-list">
      <li v-for="metric in metrics" :key="`${metric.columnName ?? ''}:${metric.name}`" class="flex items-center justify-between py-3">
        <div>
          <p class="text-sm font-medium">
            {{ metric.name }}
            <span v-if="metric.columnName" class="ml-2 text-xs text-muted-foreground">@{{ metric.columnName }}</span>
          </p>
          <p class="mt-0.5 text-xs text-muted-foreground">
            {{ metric.metricType ?? "-" }}<template v-if="metric.expression"> · {{ metric.expression }}</template>
          </p>
        </div>
        <Button
          variant="ghost"
          size="sm"
          class="text-destructive"
          :data-testid="`remove-metric-${metric.name}`"
          @click="removeMetric(metric)"
        >
          <Trash2 class="h-4 w-4" />
        </Button>
      </li>
    </ul>
    <div v-else class="px-5 py-4 text-sm text-muted-foreground" data-testid="custom-metric-empty">
      暂无自定义指标
    </div>
  </div>
</template>
