<script setup lang="ts">
/**
 * 套件执行历史 tab（C8 5.3）：executionSummary 五计数徽标 + 套件成员
 * 最新结果行；点击行复用 C4 执行结果弹窗（TestCaseResultDialog）查看
 * testResultValue 与失败行样本。
 */
import { onMounted, ref } from "vue";

import { Badge } from "@/components";
import { getErrorMessage, notifyError } from "@/framework/utils/feedback";
import {
  type ExecutionSummary,
  getExecutionSummary,
  getFailedRowsSample,
  getLatestTestCaseResult,
  listTestCases,
  type SampleData,
  type TestCase,
  type TestCaseExecutionResult,
} from "@/ontology/api/quality/quality";
import TestCaseResultDialog from "@/ontology/components/quality/TestCaseResultDialog.vue";

const props = defineProps<{
  entityType: string;
  fqn: string;
  entity: { id?: string; fullyQualifiedName?: string; basicEntityReference?: string };
}>();

const summary = ref<ExecutionSummary | null>(null);
const cases = ref<TestCase[]>([]);
const latestResults = ref<Record<string, TestCaseExecutionResult | null>>({});
const loading = ref(true);
const errorText = ref("");

const dialogOpen = ref(false);
const resultCase = ref<TestCase | null>(null);
const dialogResult = ref<TestCaseExecutionResult | null>(null);
const failedSample = ref<SampleData | null>(null);
const sampleLoading = ref(false);

function memberFilter(all: TestCase[]): TestCase[] {
  if (props.entity.basicEntityReference) {
    const link = `<#E::table::${props.entity.basicEntityReference}>`;
    return all.filter((item) => item.entityLink === link);
  }
  return all.filter((item) => item.testSuite?.fullyQualifiedName === props.fqn);
}

async function loadExecutions() {
  loading.value = true;
  errorText.value = "";
  try {
    const [summaryValue, all] = await Promise.all([
      props.entity.id ? getExecutionSummary(props.entity.id) : Promise.resolve(null),
      listTestCases(),
    ]);
    summary.value = summaryValue;
    cases.value = memberFilter(all);
    const entries = await Promise.all(
      cases.value
        .filter((item) => item.fullyQualifiedName)
        .map(async (item) => {
          const response = await getLatestTestCaseResult(item.fullyQualifiedName);
          return [
            item.fullyQualifiedName,
            (response.result as TestCaseExecutionResult) ?? null,
          ] as const;
        })
    );
    latestResults.value = Object.fromEntries(entries);
  } catch (error) {
    errorText.value = getErrorMessage(error, "执行历史加载失败");
  } finally {
    loading.value = false;
  }
}

function openResult(testCase: TestCase) {
  resultCase.value = testCase;
  dialogResult.value = latestResults.value[testCase.fullyQualifiedName] ?? null;
  failedSample.value = null;
  dialogOpen.value = true;
}

async function loadFailedSample() {
  if (!resultCase.value) return;
  sampleLoading.value = true;
  try {
    failedSample.value = await getFailedRowsSample(resultCase.value.id);
  } catch (error) {
    notifyError(getErrorMessage(error, "失败样本加载失败"));
  } finally {
    sampleLoading.value = false;
  }
}

const SUMMARY_ITEMS = [
  ["success", "成功", "success"],
  ["failed", "失败", "destructive"],
  ["aborted", "中止", "warning"],
  ["queued", "排队", "secondary"],
  ["total", "总数", "outline"],
] as const;

onMounted(loadExecutions);
</script>

<template>
  <div>
    <div
      v-if="errorText"
      class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm px-5 py-4 text-sm text-destructive"
      data-testid="suite-executions-error"
    >
      {{ errorText }}
    </div>

    <div
      v-else
      class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm"
      data-testid="suite-executions-panel"
    >
      <div class="border-b px-5 py-3 text-sm font-medium">执行历史</div>

      <div v-if="summary" class="flex flex-wrap items-center gap-2 px-5 py-3" data-testid="suite-execution-summary">
        <Badge
          v-for="[key, label, variant] in SUMMARY_ITEMS"
          :key="key"
          :variant="variant"
          :data-testid="`summary-${key}`"
        >
          {{ label }} {{ summary[key] }}
        </Badge>
      </div>

      <div v-if="loading" class="px-5 py-6 text-sm text-muted-foreground">加载中…</div>
      <div v-else-if="!cases.length" class="px-5 py-6 text-sm text-muted-foreground">
        套件下暂无用例结果
      </div>
      <ul v-else class="divide-y px-5 py-2">
        <li
          v-for="testCase in cases"
          :key="testCase.id"
          class="flex cursor-pointer items-center justify-between gap-3 py-2 hover:bg-muted/40"
          :data-testid="`execution-row-${testCase.fullyQualifiedName}`"
          @click="openResult(testCase)"
        >
          <div class="min-w-0">
            <span class="text-sm font-medium">{{ testCase.displayName || testCase.name }}</span>
            <span class="ml-2 text-xs text-muted-foreground">{{ testCase.fullyQualifiedName }}</span>
          </div>
          <Badge
            v-if="latestResults[testCase.fullyQualifiedName]?.testCaseStatus"
            :variant="latestResults[testCase.fullyQualifiedName]?.testCaseStatus === 'Success' ? 'success' : latestResults[testCase.fullyQualifiedName]?.testCaseStatus === 'Failed' ? 'destructive' : 'secondary'"
          >
            {{ latestResults[testCase.fullyQualifiedName]?.testCaseStatus }}
          </Badge>
          <span v-else class="text-xs text-muted-foreground">无结果</span>
        </li>
      </ul>
    </div>

    <TestCaseResultDialog
      :open="dialogOpen"
      :test-case-name="resultCase?.name"
      :result="dialogResult"
      :failed-sample="failedSample"
      :sample-loading="sampleLoading"
      @update:open="(value) => (dialogOpen = value)"
      @load-sample="loadFailedSample"
    />
  </div>
</template>
