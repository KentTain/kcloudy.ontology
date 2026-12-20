<script setup lang="ts">
/**
 * 执行结果弹窗（C4 抽取共享）：状态徽标 / testResultValue / 通过失败行 /
 * 失败行样本表（执行内联 sampleData 直显，无则按钮经 load-sample 事件拉取）。
 * QualityPage 与套件详情执行历史 tab 复用。
 */
import { Badge, Button, Modal } from "@/components";
import type { SampleData, TestCaseExecutionResult } from "@/ontology/api/quality/quality";

defineProps<{
  open: boolean;
  loading?: boolean;
  testCaseName?: string;
  result: TestCaseExecutionResult | null;
  failedSample: SampleData | null;
  sampleLoading?: boolean;
}>();

const emit = defineEmits<{
  (e: "update:open", value: boolean): void;
  (e: "load-sample"): void;
}>();

function statusVariant(status?: string): "success" | "destructive" | "warning" | "secondary" {
  if (status === "Success") return "success";
  if (status === "Failed") return "destructive";
  if (status === "Aborted") return "warning";
  return "secondary";
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "-";
  return typeof value === "string" ? value : JSON.stringify(value);
}
</script>

<template>
  <Modal
    :model-value="open"
    size="lg"
    :title="`执行结果 — ${testCaseName ?? ''}`"
    @update:model-value="(value: boolean) => emit('update:open', value)"
  >
    <div
      v-if="loading"
      class="py-6 text-center text-sm text-muted-foreground"
      data-testid="result-loading"
    >
      执行中...
    </div>
    <div v-else-if="result" class="space-y-3 py-2" data-testid="result-detail">
      <div class="flex flex-wrap items-center gap-2">
        <Badge :variant="statusVariant(result.testCaseStatus)">
          {{ result.testCaseStatus ?? "未知" }}
        </Badge>
        <span v-if="result.timestamp" class="text-xs text-muted-foreground">
          {{ result.timestamp }}
        </span>
      </div>
      <div class="grid grid-cols-2 gap-2 text-sm">
        <div>
          <span class="text-muted-foreground">测试结果值：</span>
          <span data-testid="result-test-value">{{ formatValue(result.testResultValue) }}</span>
        </div>
        <div>
          <span class="text-muted-foreground">通过/失败行：</span>
          {{ result.passedRows ?? "-" }} / {{ result.failedRows ?? "-" }}
        </div>
        <div v-if="result.testDefinition">
          <span class="text-muted-foreground">测试定义：</span>{{ result.testDefinition }}
        </div>
        <div v-if="result.executedBy">
          <span class="text-muted-foreground">执行器：</span>{{ result.executedBy }}
        </div>
      </div>

      <div
        v-if="result.testCaseStatus === 'Failed'"
        class="rounded-md border p-3"
        data-testid="failed-sample-section"
      >
        <div class="mb-2 flex items-center justify-between">
          <span class="text-sm font-medium">失败行样本</span>
          <Button
            v-if="!failedSample"
            size="sm"
            variant="outline"
            :disabled="sampleLoading"
            @click="emit('load-sample')"
          >
            {{ sampleLoading ? "加载中..." : "查看失败样本" }}
          </Button>
        </div>
        <table
          v-if="failedSample?.columns?.length"
          class="w-full text-xs"
          data-testid="failed-sample-table"
        >
          <thead>
            <tr class="border-b text-left text-muted-foreground">
              <th v-for="column in failedSample.columns" :key="column.name" class="px-2 py-1">
                {{ column.name }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(row, index) in failedSample.rows"
              :key="index"
              class="border-b last:border-b-0"
            >
              <td v-for="(cell, cellIndex) in row" :key="cellIndex" class="px-2 py-1">
                {{ formatValue(cell) }}
              </td>
            </tr>
          </tbody>
        </table>
        <p v-else class="text-xs text-muted-foreground">暂无存储的失败样本</p>
      </div>
    </div>
    <div v-else class="py-6 text-center text-sm text-muted-foreground">该用例尚无执行结果</div>
    <template #footer>
      <Button variant="outline" @click="emit('update:open', false)">关闭</Button>
    </template>
  </Modal>
</template>
