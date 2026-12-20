<script setup lang="ts">
/**
 * 套件用例 tab（C8 5.2）：双形态成员聚合——basic 按 entityLink 前缀只读
 * （归属实体提示），logical 按 payload.testSuite 挂载关系列用例并支持
 * 挂载弹窗（bulk PUT）与逐行摘除（DELETE，confirm 后生效）。
 */
import { computed, onMounted, ref } from "vue";

import { Button } from "@/components";
import {
  confirmAction,
  getErrorMessage,
  notifyError,
  notifySuccess,
} from "@/framework/utils/feedback";
import {
  getLatestTestCaseResult,
  listTestCases,
  mountLogicalTestCases,
  removeLogicalTestCase,
  type TestCase,
} from "@/ontology/api/quality/quality";

const props = defineProps<{
  entityType: string;
  fqn: string;
  entity: { id?: string; fullyQualifiedName?: string; basicEntityReference?: string };
}>();

const cases = ref<TestCase[]>([]);
const latestStatus = ref<Record<string, string>>({});
const loading = ref(true);
const errorText = ref("");
const mountOpen = ref(false);
const mounting = ref(false);
const selectedCaseIds = ref<string[]>([]);

const isBasic = computed(() => Boolean(props.entity.basicEntityReference));
const formLabel = computed(() => (isBasic.value ? "basic" : "logical"));

const mountedFqns = computed(() => new Set(cases.value.map((item) => item.fullyQualifiedName)));

const mountCandidates = ref<TestCase[]>([]);

async function loadCases() {
  loading.value = true;
  errorText.value = "";
  try {
    const all = await listTestCases();
    cases.value = isBasic.value
      ? all.filter(
          (item) => item.entityLink === `<#E::table::${props.entity.basicEntityReference}>`
        )
      : all.filter((item) => item.testSuite?.fullyQualifiedName === props.fqn);
    const entries = await Promise.all(
      cases.value
        .filter((item) => item.fullyQualifiedName)
        .map(async (item) => {
          const response = await getLatestTestCaseResult(item.fullyQualifiedName);
          return [item.fullyQualifiedName, response.result?.status ?? "-"] as const;
        })
    );
    latestStatus.value = Object.fromEntries(entries);
  } catch (error) {
    errorText.value = getErrorMessage(error, "用例加载失败");
  } finally {
    loading.value = false;
  }
}

function openMountDialog() {
  mountOpen.value = true;
  selectedCaseIds.value = [];
  listTestCases()
    .then((all) => {
      mountCandidates.value = all.filter((item) => !mountedFqns.value.has(item.fullyQualifiedName));
    })
    .catch(() => {
      mountCandidates.value = [];
    });
}

async function confirmMount() {
  if (!selectedCaseIds.value.length || !props.entity.id || mounting.value) return;
  mounting.value = true;
  try {
    await mountLogicalTestCases(props.entity.id, selectedCaseIds.value);
    notifySuccess(`已挂载 ${selectedCaseIds.value.length} 个用例`);
    mountOpen.value = false;
    await loadCases();
  } catch (error) {
    notifyError(getErrorMessage(error, "挂载失败"));
  } finally {
    mounting.value = false;
  }
}

async function unmountCase(testCase: TestCase) {
  if (!props.entity.id) return;
  if (!(await confirmAction(`确定从套件摘除用例「${testCase.name}」？`))) return;
  try {
    await removeLogicalTestCase(props.entity.id, testCase.id);
    notifySuccess(`已摘除用例: ${testCase.name}`);
    await loadCases();
  } catch (error) {
    notifyError(getErrorMessage(error, "摘除失败"));
  }
}

onMounted(loadCases);
</script>

<template>
  <div>
    <div
      v-if="errorText"
      class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm px-5 py-4 text-sm text-destructive"
      data-testid="suite-cases-error"
    >
      {{ errorText }}
    </div>

    <div
      v-else
      class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm"
      data-testid="suite-cases-panel"
    >
      <div class="flex items-center justify-between border-b px-5 py-3">
        <div class="flex items-center gap-2">
          <span class="text-sm font-medium">套件用例</span>
          <span
            class="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary"
            data-testid="suite-form-badge"
          >
            {{ formLabel }}
          </span>
        </div>
        <Button
          v-if="!isBasic"
          size="sm"
          variant="outline"
          data-testid="mount-cases-button"
          @click="openMountDialog"
        >
          挂载用例
        </Button>
      </div>

      <div v-if="isBasic" class="px-5 py-2 text-xs text-muted-foreground" data-testid="basic-readonly-hint">
        basic 套件跟随实体 {{ entity.basicEntityReference }}，用例在该实体的质量定义中管理（只读）。
      </div>

      <div v-if="loading" class="px-5 py-6 text-sm text-muted-foreground">加载中…</div>
      <div v-else-if="!cases.length" class="px-5 py-6 text-sm text-muted-foreground">
        套件下暂无用例
      </div>
      <ul v-else class="divide-y px-5 py-2">
        <li
          v-for="testCase in cases"
          :key="testCase.id"
          class="flex items-center justify-between gap-3 py-2"
          :data-testid="`suite-case-row-${testCase.fullyQualifiedName}`"
        >
          <div class="min-w-0">
            <span class="text-sm font-medium">{{ testCase.displayName || testCase.name }}</span>
            <span class="ml-2 text-xs text-muted-foreground">{{ testCase.fullyQualifiedName }}</span>
          </div>
          <div class="flex shrink-0 items-center gap-2">
            <span
              class="rounded-full px-2 py-0.5 text-xs"
              :data-testid="`suite-case-status-${testCase.fullyQualifiedName}`"
            >
              {{ latestStatus[testCase.fullyQualifiedName] ?? "-" }}
            </span>
            <Button
              v-if="!isBasic"
              variant="ghost"
              size="sm"
              :data-testid="`unmount-${testCase.fullyQualifiedName}`"
              @click="unmountCase(testCase)"
            >
              摘除
            </Button>
          </div>
        </li>
      </ul>

      <div v-if="mountOpen" class="border-t px-5 py-4" data-testid="mount-form">
        <div class="mb-2 text-sm font-medium">选择要挂载的用例</div>
        <div v-if="!mountCandidates.length" class="text-sm text-muted-foreground">
          没有可挂载的用例
        </div>
        <div v-else class="space-y-1">
          <label
            v-for="candidate in mountCandidates"
            :key="candidate.id"
            class="flex items-center gap-2 text-sm"
            :data-testid="`mount-case-${candidate.id}`"
          >
            <input v-model="selectedCaseIds" type="checkbox" :value="candidate.id" />
            <span>{{ candidate.name }}</span>
            <span class="text-xs text-muted-foreground">{{ candidate.fullyQualifiedName }}</span>
          </label>
        </div>
        <Button
          class="mt-3"
          size="sm"
          :disabled="mounting || !selectedCaseIds.length"
          data-testid="confirm-mount"
          @click="confirmMount"
        >
          确认挂载
        </Button>
      </div>
    </div>
  </div>
</template>
