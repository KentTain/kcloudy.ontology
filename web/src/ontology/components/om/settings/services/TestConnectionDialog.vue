<template>
  <div class="rounded-md border bg-background px-4 py-3 text-sm">
    <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div class="min-w-0 space-y-1">
        <div class="flex items-center gap-2">
          <h3 class="font-medium">连接测试</h3>
          <Badge class="h-6 px-2 leading-5 rounded-lg" :class="statusBadgeClass" :variant="statusBadgeVariant">
            {{ statusLabel }}
          </Badge>
        </div>
        <p class="text-muted-foreground">{{ message }}</p>
        <p class="text-xs text-destructive" v-if="airflowError">{{ airflowError }}</p>
        <p class="text-xs text-muted-foreground" v-if="!allowTestConnection">当前连接器没有对应的 OpenMetadata 连接测试定义。</p>
      </div>
      <div class="flex shrink-0 items-center gap-2">
        <Button type="button" variant="ghost" v-if="hasStarted" :disabled="isTestingConnection" @click="dialogOpen = true">
          <ListChecksIcon class="size-4" />
          查看详情
        </Button>
        <Button type="button" variant="outline" :disabled="testButtonDisabled" @click="handleTestConnection">
          <Loader2Icon class="size-4 animate-spin" v-if="isTestingConnection" />
          <PlugZapIcon class="size-4" v-else />
          测试连接
        </Button>
      </div>
    </div>
  </div>

  <Dialog :open="dialogOpen" @update:open="handleDialogOpenChange">
    <DialogContent class="max-h-[90vh] max-w-3xl grid-rows-[auto_minmax(0,1fr)_auto] p-0 sm:max-w-3xl" z-index="70">
      <DialogHeader class="border-b px-6 pt-6 pb-4">
        <DialogTitle>连接状态</DialogTitle>
        <DialogDescription>
          {{ dialogDescription }}
        </DialogDescription>
      </DialogHeader>

      <div class="min-h-0 overflow-y-auto px-6 py-2">
        <div class="space-y-5">
          <Alert variant="destructive" v-if="errorMessage">
            <AlertCircleIcon class="size-4" />
            <AlertTitle>连接测试失败</AlertTitle>
            <AlertDescription>{{ errorMessage }}</AlertDescription>
          </Alert>

          <div class="space-y-2">
            <div class="flex items-center justify-between gap-3 text-sm">
              <span class="text-muted-foreground">测试进度</span>
              <span class="font-medium">{{ progress }}%</span>
            </div>
            <Progress :model-value="progress" />
          </div>

          <Alert v-if="isConnectionTimeout">
            <ClockAlertIcon class="size-4" />
            <AlertTitle>连接测试超时</AlertTitle>
            <AlertDescription>{{ message }}</AlertDescription>
          </Alert>

          <div class="grid gap-3">
            <div class="rounded-md border p-4" v-for="step in visibleSteps" :key="step.name" :class="stepCardClass(step)">
              <div class="flex items-start justify-between gap-3">
                <div class="min-w-0">
                  <div class="flex items-center gap-2">
                    <span class="text-destructive" v-if="step.mandatory">*</span>
                    <h4 class="wrap-break-word text-sm font-medium">{{ step.name }}</h4>
                  </div>
                  <p class="mt-1 text-xs text-muted-foreground" v-if="step.description">
                    {{ step.description }}
                  </p>
                </div>
                <Badge :class="stepBadgeClass(step)" :variant="stepBadgeVariant(step)">
                  {{ stepStatusLabel(step) }}
                </Badge>
              </div>

              <div class="mt-3 text-sm text-muted-foreground" v-if="stepResult(step)?.message">
                {{ stepResult(step)?.message }}
              </div>

              <details class="mt-3 rounded-md border bg-muted/20" v-if="stepResult(step)?.errorLog">
                <summary class="flex cursor-pointer items-center justify-between gap-2 px-3 py-2 text-sm font-medium">
                  <span>错误日志</span>
                  <Button class="size-7" size="icon" type="button" variant="ghost" @click.prevent="copyLog(stepResult(step)?.errorLog)">
                    <CopyIcon class="size-3.5" />
                    <span class="sr-only">复制日志</span>
                  </Button>
                </summary>
                <pre
                  class="max-h-72 overflow-auto whitespace-pre-wrap wrap-break-word border-t p-3 text-xs leading-relaxed text-muted-foreground">{{ stepResult(step)?.errorLog }}</pre>
              </details>
            </div>

            <div class="rounded-md border border-dashed px-4 py-8 text-center text-sm text-muted-foreground" v-if="!visibleSteps.length">
              暂无连接测试步骤。
            </div>
          </div>

          <details class="rounded-md border" v-if="workflowErrorLog">
            <summary class="cursor-pointer px-3 py-2 text-sm font-medium">Workflow 错误日志</summary>
            <pre
              class="max-h-72 overflow-auto whitespace-pre-wrap wrap-break-word border-t p-3 text-xs leading-relaxed text-muted-foreground">{{ workflowErrorLog }}</pre>
          </details>
        </div>
      </div>

      <DialogFooter class="m-0 border-t px-6 py-4">
        <Button type="button" variant="outline" v-if="!isTestingConnection && (testStatus === 'Failed' || isConnectionTimeout)" @click="handleTestConnection">
          <RotateCcwIcon class="size-4" />
          重试
        </Button>
        <Button type="button" :disabled="isTestingConnection" @click="dialogOpen = false"> 完成 </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import {
  AlertCircleIcon,
  ClockAlertIcon,
  CopyIcon,
  ListChecksIcon,
  Loader2Icon,
  PlugZapIcon,
  RotateCcwIcon,
} from "lucide-vue-next";
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Progress } from "@/components/ui/progress";
import {
  ApiError,
  type CreateTestConnectionWorkflowPayload,
  metadataClient,
  type PipelineServiceStatus,
  type ServiceCategory,
  type TestConnectionServiceType,
  type TestConnectionStep,
  type TestConnectionStepResult,
  type TestConnectionWorkflow,
} from "@/ontology/api/om";

const props = withDefaults(
  defineProps<{
    connectionConfig: Record<string, unknown>;
    disabled?: boolean;
    /** false = 新服务向导（未保存）：走请求体直测端点；true = 按名测试并落结果 */
    serviceSaved?: boolean;
    serviceCategory: ServiceCategory;
    serviceName?: string;
    serviceType: string;
    validate?: () => boolean;
  }>(),
  {
    disabled: false,
    serviceSaved: true,
    serviceName: "",
    validate: undefined,
  }
);

const SERVICE_TYPE_BY_CATEGORY: Record<ServiceCategory, TestConnectionServiceType> = {
  apiServices: "Api",
  dashboardServices: "Dashboard",
  databaseServices: "Database",
  driveServices: "Drive",
  messagingServices: "Messaging",
  metadataServices: "Metadata",
  mlmodelServices: "MlModel",
  pipelineServices: "Pipeline",
  searchServices: "Search",
  securityServices: "Security",
  storageServices: "Storage",
};

const dialogOpen = ref(false);
const isTestingConnection = ref(false);
const airflowLoading = ref(false);
const airflowAvailable = ref(true);
const airflowError = ref("");
const message = ref("配置连接参数后，可以在保存服务前测试连接。");
const errorMessage = ref("");
const progress = ref(0);
const isConnectionTimeout = ref(false);
const testConnectionSteps = ref<TestConnectionStep[]>([]);
const testConnectionStepResults = ref<TestConnectionStepResult[]>([]);
const currentWorkflow = ref<TestConnectionWorkflow>();
const testStatus = ref<"Successful" | "Failed" | "Warning" | undefined>();

let abortController: AbortController | undefined;
let airflowAbortController: AbortController | undefined;
let pollingTimer: ReturnType<typeof setInterval> | undefined;
let timeoutTimer: ReturnType<typeof setTimeout> | undefined;

const hasStarted = computed(
  () =>
    isTestingConnection.value ||
    Boolean(testStatus.value) ||
    isConnectionTimeout.value ||
    testConnectionSteps.value.length > 0
);
const testButtonDisabled = computed(
  () =>
    props.disabled ||
    isTestingConnection.value ||
    airflowLoading.value ||
    !airflowAvailable.value ||
    !allowTestConnection.value ||
    !props.serviceType
);
const allowTestConnection = computed(() => {
  const serviceType = props.serviceType.trim();
  if (!serviceType || serviceType.startsWith("Custom")) {
    return false;
  }
  if (props.serviceCategory === "apiServices") {
    return serviceType === "Rest" || serviceType === "REST";
  }
  return true;
});
const visibleSteps = computed(() => testConnectionSteps.value);
const workflowErrorLog = computed(() => currentWorkflow.value?.response?.errorLog);
const statusLabel = computed(() => {
  if (airflowLoading.value) {
    return "检查中";
  }
  if (!airflowAvailable.value) {
    return "不可用";
  }
  if (isTestingConnection.value) {
    return "测试中";
  }
  if (testStatus.value === "Successful") {
    return "成功";
  }
  if (testStatus.value === "Warning") {
    return "警告";
  }
  if (testStatus.value === "Failed" || isConnectionTimeout.value) {
    return "失败";
  }
  return "未测试";
});
const statusBadgeVariant = computed(() =>
  testStatus.value === "Failed" || isConnectionTimeout.value ? "destructive" : "secondary"
);
const statusBadgeClass = computed(() => {
  if (testStatus.value === "Successful") {
    return "bg-emerald-600 text-white hover:bg-emerald-500";
  }
  if (testStatus.value === "Warning") {
    return "bg-amber-500 text-white hover:bg-amber-500";
  }
  return "";
});
const dialogDescription = computed(() => {
  if (isTestingConnection.value) {
    return "正在通过 OpenMetadata Automation Workflow 执行连接测试。";
  }
  return message.value;
});

onMounted(() => {
  void loadAirflowStatus();
});

onUnmounted(() => {
  airflowAbortController?.abort();
  abortActiveRequest();
});

watch(
  () => [props.serviceCategory, props.serviceType],
  () => {
    resetState();
    void loadAirflowStatus();
  }
);

async function loadAirflowStatus() {
  airflowAbortController?.abort();
  airflowLoading.value = true;
  airflowError.value = "";
  const controller = new AbortController();
  airflowAbortController = controller;
  try {
    const status = await metadataClient.api.settingsServices.getAirflowStatus(controller.signal);
    airflowAvailable.value = isPipelineServiceAvailable(status);
    airflowError.value = airflowAvailable.value
      ? ""
      : status.message || "Airflow / 采集任务服务当前不可用，无法执行连接测试。";
  } catch (error) {
    if (isAbortError(error)) {
      return;
    }
    airflowAvailable.value = false;
    airflowError.value =
      error instanceof Error ? error.message : "无法获取 Airflow / 采集任务服务状态。";
  } finally {
    if (airflowAbortController === controller) {
      airflowAbortController = undefined;
      airflowLoading.value = false;
    }
  }
}

async function handleTestConnection() {
  if (props.validate && !props.validate()) {
    return;
  }
  if (!props.serviceType) {
    toast.error("请选择连接器");
    return;
  }
  if (!airflowAvailable.value) {
    toast.error(airflowError.value || "Airflow / 采集任务服务当前不可用");
    return;
  }
  if (!allowTestConnection.value) {
    toast.error("自定义连接器没有对应的连接测试定义");
    return;
  }

  await testConnection();
}

async function testConnection() {
  abortActiveRequest();

  abortController = new AbortController();
  resetState();
  isTestingConnection.value = true;
  dialogOpen.value = true;
  message.value = "正在测试连接...";

  const { ingestionRunner, ...connectionConfig } = props.connectionConfig as Record<
    string,
    unknown
  > & {
    ingestionRunner?: string;
  };

  const workflowPayload: CreateTestConnectionWorkflowPayload = {
    name: getTestConnectionName(props.serviceType),
    request: {
      connection: {
        config: connectionConfig,
      },
      connectionType: props.serviceType,
      ...(ingestionRunner ? { ingestionRunner: String(ingestionRunner) } : {}),
      ...(props.serviceName ? { serviceName: props.serviceName } : {}),
      serviceType: SERVICE_TYPE_BY_CATEGORY[props.serviceCategory],
    },
    workflowType: "TEST_CONNECTION",
  };

  try {
    const definition = await metadataClient.api.settingsServices.getTestConnectionDefinitionByName(
      `${props.serviceType}.testConnectionDefinition`,
      abortController.signal
    );
    testConnectionSteps.value = definition.steps ?? [];
    progress.value = 10;

    // F4（批7）：automations/workflows 面后端无——改同步连通测试。
    // 未保存（新服务向导）走请求体直测 POST /{collection}/testConnection
    // （OM TestServiceConnectionRequest 语义，不落库）；已保存保持按名
    // GET（结果落 payload.testConnectionResult 供详情回读）
    progress.value = 40;
    const result = props.serviceSaved
      ? await testSavedServiceConnection(connectionConfig)
      : ((await metadataClient.api.settingsServices.testServiceConnectionByRequest(
          props.serviceCategory,
          workflowPayload.request,
          abortController.signal
        )) as { steps?: TestConnectionStepResult[] } | undefined);
    testConnectionStepResults.value = result?.steps ?? [];
    currentWorkflow.value = {
      id: "sync",
      status: "Successful",
      response: result,
    } as TestConnectionWorkflow;
    applyCompletionStatus(currentWorkflow.value);
  } catch (error) {
    if (isAbortError(error)) {
      return;
    }
    progress.value = 100;
    testStatus.value = "Failed";
    message.value = "连接测试失败";
    errorMessage.value = normalizeErrorMessage(error);
    toast.error(errorMessage.value);
  } finally {
    clearTimers();
    isTestingConnection.value = false;
    abortController = undefined;
  }
}

async function testSavedServiceConnection(connectionConfig: Record<string, unknown>) {
  const fqn = props.serviceName || connectionConfig?.name;
  if (!fqn) {
    throw new Error("缺少服务标识，无法执行连通测试");
  }
  return metadataClient.api.settingsServices.testServiceConnection(
    props.serviceCategory,
    String(fqn),
    abortController?.signal
  ) as Promise<{ steps?: TestConnectionStepResult[] } | undefined>;
}

function applyCompletionStatus(workflow: TestConnectionWorkflow) {
  progress.value = 100;
  const response = workflow.response;
  const steps = response?.steps ?? [];
  const success = response?.status === "Successful" || response?.success === true;

  if (success) {
    testStatus.value = "Successful";
    message.value = "连接测试成功";
    return;
  }

  const hasMandatoryFailure = steps.some((step) => step.mandatory && !step.passed);
  testStatus.value = hasMandatoryFailure ? "Failed" : "Warning";
  message.value = hasMandatoryFailure
    ? response?.message || "连接测试失败，请查看步骤日志。"
    : response?.message || "连接测试完成，但存在非必需步骤告警。";
}

function stepResult(step: TestConnectionStep) {
  return testConnectionStepResults.value.find((item) => item.name === step.name);
}

function stepStatusLabel(step: TestConnectionStep) {
  const result = stepResult(step);
  if (!result) {
    return isTestingConnection.value ? "等待中" : "未执行";
  }
  if (result.passed) {
    return "成功";
  }
  return result.mandatory ? "失败" : "警告";
}

function stepBadgeVariant(step: TestConnectionStep) {
  const result = stepResult(step);
  return result && !result.passed && result.mandatory ? "destructive" : "secondary";
}

function stepBadgeClass(step: TestConnectionStep) {
  const result = stepResult(step);
  if (!result) {
    return "";
  }
  if (result.passed) {
    return "bg-emerald-600 text-white hover:bg-emerald-500";
  }
  if (!result.mandatory) {
    return "bg-amber-600 text-white hover:bg-amber-500";
  }
  return "";
}

function stepCardClass(step: TestConnectionStep) {
  const result = stepResult(step);
  if (!result) {
    return "";
  }
  if (result.passed) {
    return "border-emerald-200 bg-emerald-50/60";
  }
  if (!result.mandatory) {
    return "border-amber-200 bg-amber-50/60";
  }
  return "border-destructive/30 bg-destructive/5";
}

async function copyLog(log?: string) {
  if (!log) {
    return;
  }
  try {
    await navigator.clipboard.writeText(log);
    toast.success("日志已复制");
  } catch {
    toast.error("复制日志失败");
  }
}

function handleDialogOpenChange(open: boolean) {
  if (!open && isTestingConnection.value) {
    abortActiveRequest();
    isTestingConnection.value = false;
    message.value = "连接测试已取消";
  }
  dialogOpen.value = open;
}

function resetState() {
  clearTimers();
  progress.value = 0;
  isConnectionTimeout.value = false;
  errorMessage.value = "";
  testConnectionSteps.value = [];
  testConnectionStepResults.value = [];
  currentWorkflow.value = undefined;
  testStatus.value = undefined;
  message.value = "配置连接参数后，可以在保存服务前测试连接。";
}

function clearTimers() {
  if (pollingTimer) {
    clearInterval(pollingTimer);
    pollingTimer = undefined;
  }
  if (timeoutTimer) {
    clearTimeout(timeoutTimer);
    timeoutTimer = undefined;
  }
}

function abortActiveRequest() {
  clearTimers();
  abortController?.abort();
}

function isPipelineServiceAvailable(status: PipelineServiceStatus) {
  if (status.successful === true) {
    return true;
  }

  const normalized = String(status.status ?? "").toLowerCase();
  if (!normalized) {
    return true;
  }

  return !["disabled", "failed", "unhealthy", "down", "error"].includes(normalized);
}

function getTestConnectionName(connectionType: string) {
  const random = globalThis.crypto?.randomUUID?.().replaceAll("-", "").slice(0, 8);
  const suffix = random || Math.random().toString(36).slice(2, 10);
  return `test-connection-${connectionType}-${suffix}`;
}

function normalizeErrorMessage(error: unknown) {
  if (error instanceof ApiError) {
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "连接测试失败";
}

function isAbortError(error: unknown) {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && (error.name === "AbortError" || /aborted/i.test(error.message)))
  );
}

void [
  Alert,
  AlertCircleIcon,
  AlertDescription,
  AlertTitle,
  Badge,
  Button,
  ClockAlertIcon,
  CopyIcon,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  hasStarted,
  handleDialogOpenChange,
  handleTestConnection,
  ListChecksIcon,
  Loader2Icon,
  PlugZapIcon,
  Progress,
  RotateCcwIcon,
  statusBadgeClass,
  statusBadgeVariant,
  statusLabel,
  stepBadgeClass,
  stepBadgeVariant,
  stepCardClass,
  stepStatusLabel,
  testButtonDisabled,
  visibleSteps,
  workflowErrorLog,
  copyLog,
  dialogDescription,
];
</script>
