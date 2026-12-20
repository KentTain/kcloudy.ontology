<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/correctness/noUnusedVariables: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/style/useImportType: Vue SFC template component imports are runtime bindings.
import { Loader2Icon, PlusIcon, RefreshCwIcon, Trash2Icon, XIcon } from "lucide-vue-next";
import { computed, reactive, ref } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
import { Alert, AlertDescription } from "@/components/ui/alert";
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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  type AlertAuthType,
  type AlertDestination,
  type AlertFilterRule,
  type AlertFormValues,
  type AlertHttpMethod,
  type AlertProviderType,
  type AlertResourceFunctionsResponse,
  type AlertRuleInput,
  type AlertType,
  type EventSubscription,
  type FilterResourceDescriptor,
  type KeyValuePair,
  metadataClient,
  type SubscriptionCategory,
  type SubscriptionType,
} from "@/ontology/api/om";
import {
  type AlertOption,
  authTypeOptions,
  defaultFormValues,
  destinationTypeLabel,
  effectLabel,
  endpointPlaceholder,
  externalDestinationOptions,
  formValuesFromAlert,
  httpMethodOptions,
  internalDestinationOptions,
  isInternalDestination,
  optionFromValue,
  ruleDisplayName,
  singleOptionValue,
  stringToReceivers,
  subscriptionTypeOptions,
} from "./alert-options";

const urlPlaceholder = "https://auth.example.com/oauth/token";

const props = withDefaults(
  defineProps<{
    alertType?: AlertType;
    copy?: {
      createTitle?: string;
      description?: string;
      editTitle?: string;
    };
    mode?: "notification" | "observability";
    provider?: AlertProviderType;
    resourceFunctionsLoader?: () => Promise<AlertResourceFunctionsResponse>;
    showTriggers?: boolean;
  }>(),
  {
    alertType: "Observability",
    mode: "observability",
    provider: "user",
    showTriggers: true,
  }
);

const emit = defineEmits<{
  saved: [alert: EventSubscription];
}>();

const open = ref(false);
const saveLoading = ref(false);
const functionsLoading = ref(false);
const originalAlert = ref<EventSubscription>();
const filterResources = ref<FilterResourceDescriptor[]>([]);
const validationErrors = ref<string[]>([]);
const values = reactive<AlertFormValues>(defaultFormValues());

const isEdit = computed(() => Boolean(originalAlert.value));
const title = computed(() =>
  isEdit.value ? (props.copy?.editTitle ?? "编辑通知") : (props.copy?.createTitle ?? "添加通知")
);
const dialogDescription = computed(
  () =>
    props.copy?.description ??
    (props.mode === "notification"
      ? "配置订阅通知的来源、过滤条件、触发事件和通知目的地。"
      : "配置观测通知的来源、过滤条件、触发事件和通知目的地。")
);
const sourceOptions = computed<AlertOption[]>(() =>
  filterResources.value
    .map((resource) => resource.name)
    .filter((name): name is string => Boolean(name))
    .map((name) => ({ label: name, value: name }))
);
const selectedSource = computed(() => values.resources[0]);
const selectedResource = computed(() =>
  filterResources.value.find((resource) => resource.name === selectedSource.value)
);
const supportedFilters = computed(() => selectedResource.value?.supportedFilters ?? []);
const supportedActions = computed(() => selectedResource.value?.supportedActions ?? []);
const canAddFilter = computed(
  () => (values.input.filters?.length ?? 0) < Math.max(supportedFilters.value.length, 1)
);
const canAddAction = computed(
  () =>
    props.showTriggers &&
    (values.input.actions?.length ?? 0) < Math.max(supportedActions.value.length, 1)
);

function openCreateDialog() {
  originalAlert.value = undefined;
  resetValues(defaultFormValues({ alertType: props.alertType, provider: props.provider }));
  open.value = true;
  void ensureResourceFunctions();
}

function openEditDialog(alert: EventSubscription) {
  originalAlert.value = alert;
  resetValues(
    formValuesFromAlert(alert, {
      alertType: props.alertType,
      provider: props.provider,
    })
  );
  open.value = true;
  void ensureResourceFunctions();
}

defineExpose({
  openCreateDialog,
  openEditDialog,
});

async function ensureResourceFunctions(force = false) {
  if (!force && filterResources.value.length > 0) {
    return;
  }

  functionsLoading.value = true;
  try {
    const loadResourceFunctions =
      props.resourceFunctionsLoader ??
      (props.mode === "notification"
        ? metadataClient.api.alerts.getNotificationResourceFunctions
        : metadataClient.api.alerts.getObservabilityResourceFunctions);
    const response = await loadResourceFunctions();
    filterResources.value = response.data ?? [];
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "通知资源配置加载失败");
  } finally {
    functionsLoading.value = false;
  }
}

function resetValues(next: AlertFormValues) {
  Object.assign(values, {
    ...next,
    destinations: next.destinations.map((destination) => ({
      ...destination,
      config: { ...destination.config },
    })),
    input: {
      actions: [...(next.input.actions ?? [])],
      filters: [...(next.input.filters ?? [])],
    },
    resources: [...next.resources],
  });
  validationErrors.value = [];
}

function closeDialog() {
  open.value = false;
}

function updateOpen(next: boolean) {
  open.value = next;
}

function onSourceChange(option: AlertOption | null) {
  const value = singleOptionValue(option);
  values.resources = value ? [value] : [];
  values.input = { actions: [], filters: [] };
  values.destinations = [];
}

function addFilter() {
  values.input.filters = [...(values.input.filters ?? []), { effect: "include", name: undefined }];
}

function addAction() {
  values.input.actions = [...(values.input.actions ?? []), { effect: "include", name: undefined }];
}

function removeRule(collection: "actions" | "filters", index: number) {
  values.input[collection] = (values.input[collection] ?? []).filter(
    (_, itemIndex) => itemIndex !== index
  );
}

function onRuleChange(
  collection: "actions" | "filters",
  index: number,
  option: AlertOption | null
) {
  const rule = values.input[collection]?.[index];
  if (!rule) {
    return;
  }
  rule.name = singleOptionValue(option);
  rule.arguments = [];
}

function ruleOptions(
  selectedRules: AlertRuleInput[] | undefined,
  supportedRules: AlertFilterRule[]
) {
  return supportedRules.map((rule) => ({
    disabled: selectedRules?.some((selected) => selected.name === rule.name),
    label: ruleDisplayName(rule),
    value: rule.name ?? "",
  }));
}

function supportedRuleByName(name: string | undefined, supportedRules: AlertFilterRule[]) {
  return supportedRules.find((rule) => rule.name === name);
}

function addDestination() {
  values.destinations.push({
    category: "External",
    config: {
      authType: { type: "none" },
      headers: [],
      httpMethod: "POST",
      queryParams: [],
    },
  });
}

function removeDestination(index: number) {
  values.destinations = values.destinations.filter((_, itemIndex) => itemIndex !== index);
}

function onDestinationTypeChange(destination: AlertDestination, option: AlertOption | null) {
  const nextType = singleOptionValue(option);
  destination.destinationType = nextType as SubscriptionCategory | SubscriptionType;
  destination.config = {
    authType: { type: "none" },
    headers: [],
    httpMethod: "POST",
    queryParams: [],
  };
  destination.notifyDownstream = false;
  destination.downstreamDepth = undefined;

  if (isInternalDestination(nextType)) {
    destination.category = nextType as SubscriptionCategory;
    destination.type = "Email";
    applyInternalConfigDefaults(destination);
    return;
  }

  destination.category = "External";
  destination.type = nextType as SubscriptionType;
}

function onInternalTypeChange(
  destination: AlertDestination,
  option: AlertOption<SubscriptionType> | null
) {
  destination.type = singleOptionValue(option) ?? "Email";
  applyInternalConfigDefaults(destination);
}

function applyInternalConfigDefaults(destination: AlertDestination) {
  destination.config = destination.config ?? {};
  if (destination.category === "Admins") {
    destination.config.sendToAdmins = true;
  }
  if (destination.category === "Owners") {
    destination.config.sendToOwners = true;
  }
  if (destination.category === "Followers") {
    destination.config.sendToFollowers = true;
  }
}

function setReceivers(destination: AlertDestination, value: string) {
  destination.config = destination.config ?? {};
  destination.config.receivers = stringToReceivers(value);
}

function keyValueRows(destination: AlertDestination, field: "headers" | "queryParams") {
  destination.config = destination.config ?? {};
  const rows = destination.config[field];
  if (!Array.isArray(rows)) {
    destination.config[field] = [];
  }
  return destination.config[field] as KeyValuePair[];
}

function addKeyValue(destination: AlertDestination, field: "headers" | "queryParams") {
  keyValueRows(destination, field).push({ key: "", value: "" });
}

function removeKeyValue(
  destination: AlertDestination,
  field: "headers" | "queryParams",
  index: number
) {
  destination.config = destination.config ?? {};
  destination.config[field] = keyValueRows(destination, field).filter(
    (_, itemIndex) => itemIndex !== index
  );
}

function updateRuleArgument(rule: AlertRuleInput, argumentName: string, input: string) {
  const nextArguments = [...(rule.arguments ?? [])];
  const nextInput = stringToReceivers(input);
  const existingIndex = nextArguments.findIndex((argument) => argument.name === argumentName);

  if (existingIndex >= 0) {
    nextArguments[existingIndex] = { input: nextInput, name: argumentName };
  } else {
    nextArguments.push({ input: nextInput, name: argumentName });
  }
  rule.arguments = nextArguments;
}

function setRuleEffect(rule: AlertRuleInput, checked: unknown) {
  rule.effect = checked ? "include" : "exclude";
}

function setNotifyDownstream(destination: AlertDestination, checked: unknown) {
  const nextChecked = Boolean(checked);
  destination.notifyDownstream = nextChecked;
  if (!nextChecked) {
    destination.downstreamDepth = undefined;
  }
}

function ruleArgumentText(rule: AlertRuleInput, argumentName: string) {
  return (
    rule.arguments?.find((argument) => argument.name === argumentName)?.input?.join(", ") ?? ""
  );
}

function validateForm() {
  const errors: string[] = [];

  if (!values.displayName.trim()) {
    errors.push("请输入通知名称");
  }
  if (values.resources.length === 0) {
    errors.push("请选择通知来源");
  }
  if (values.destinations.length === 0) {
    errors.push("至少添加一个目的地");
  }

  for (const [index, filter] of (values.input.filters ?? []).entries()) {
    if (!filter.name) {
      errors.push(`请选择过滤器 ${index + 1}`);
    }
  }
  for (const [index, action] of (values.input.actions ?? []).entries()) {
    if (!props.showTriggers) {
      break;
    }
    if (!action.name) {
      errors.push(`请选择触发器 ${index + 1}`);
    }
  }
  for (const [index, destination] of values.destinations.entries()) {
    if (!destination.destinationType) {
      errors.push(`请选择目的地 ${index + 1}`);
      continue;
    }
    const isEmail = destination.type === "Email" || destination.destinationType === "Email";
    if (isEmail && !destination.config?.receivers?.length) {
      errors.push(`请填写目的地 ${index + 1} 的邮箱/接收人`);
    }
    if (
      ["Slack", "MsTeams", "GChat", "Webhook"].includes(String(destination.destinationType)) &&
      !destination.config?.endpoint?.trim()
    ) {
      errors.push(`请填写目的地 ${index + 1} 的 Endpoint URL`);
    }
    if (destination.notifyDownstream && !destination.downstreamDepth) {
      errors.push(`请填写目的地 ${index + 1} 的下游深度`);
    }
  }

  validationErrors.value = errors;
  return errors.length === 0;
}

async function testDestinations() {
  if (values.destinations.length === 0) {
    toast.warning("请先添加目的地");
    return;
  }

  try {
    const externalDestinations = values.destinations.filter(
      (destination) => destination.category === "External"
    );
    if (externalDestinations.length === 0) {
      toast.info("只有外部目的地需要测试");
      return;
    }
    await metadataClient.api.alerts.testDestination(externalDestinations);
    toast.success("目的地测试请求已发送");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "目的地测试失败");
  }
}

async function saveAlert() {
  if (!validateForm()) {
    return;
  }

  saveLoading.value = true;
  try {
    const saved = await metadataClient.api.alerts.saveAlert(values, originalAlert.value, {
      alertType: props.alertType,
      provider: props.provider,
    });
    toast.success(isEdit.value ? "通知已更新" : "通知已创建");
    emit("saved", saved);
    closeDialog();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "保存通知失败");
  } finally {
    saveLoading.value = false;
  }
}

function destinationOptions() {
  return [
    ...internalDestinationOptions.map((option) => ({
      ...option,
      label: `内部 / ${option.label}`,
    })),
    ...externalDestinationOptions.map((option) => ({
      ...option,
      label: `外部 / ${option.label}`,
    })),
  ];
}
</script>

<template>
  <Dialog :open="open" @update:open="updateOpen">
    <DialogContent class="flex max-h-[92vh] max-w-4xl flex-col gap-0 p-0 sm:max-w-4xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>
          {{ dialogDescription }}
        </DialogDescription>
      </DialogHeader>

      <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
        <div class="mb-4 rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive" v-if="validationErrors.length">
          <div v-for="error in validationErrors" :key="error">{{ error }}</div>
        </div>

        <div class="grid gap-5">
          <div class="grid gap-4 md:grid-cols-2">
            <div class="grid gap-2">
              <Label><span class="text-destructive">*</span> 名称</Label>
              <Input placeholder="例如 Data Quality Failed" v-model="values.displayName" :disabled="saveLoading" />
            </div>
            <div class="grid gap-2">
              <Label>系统名称</Label>
              <Input disabled placeholder="创建时自动生成 openMetadata_alert_xxx" v-model="values.name" />
            </div>
          </div>

          <div class="grid gap-2">
            <Label>描述</Label>
            <Textarea class="min-h-20" placeholder="说明通知的用途或触发场景" v-model="values.description" :disabled="saveLoading" />
          </div>

          <section class="grid gap-3 rounded-md border p-4">
            <div class="flex items-start justify-between gap-3">
              <div>
                <h3 class="text-sm font-medium">来源</h3>
                <p class="text-xs text-muted-foreground">选择一个 OpenMetadata 资源类型作为通知事件来源。</p>
              </div>
              <Button size="sm" type="button" variant="ghost" :disabled="functionsLoading" @click="ensureResourceFunctions(true)">
                <Loader2Icon class="size-4 animate-spin" v-if="functionsLoading" />
                <RefreshCwIcon class="size-4" v-else />
                {{ functionsLoading ? "加载中" : "刷新配置" }}
              </Button>
            </div>
            <UniversalSelect
              clearable
              :disabled="saveLoading"
              :loading="functionsLoading"
              :model-value="optionFromValue(selectedSource, sourceOptions)"
              :options="sourceOptions"
              :placeholder="functionsLoading ? '正在加载来源配置...' : '请选择来源'"
              @update:model-value="(option) => onSourceChange(option as AlertOption | null)" />
          </section>

          <section class="grid gap-3 rounded-md border p-4">
            <div class="flex items-start justify-between gap-3">
              <div>
                <h3 class="text-sm font-medium">过滤器</h3>
                <p class="text-xs text-muted-foreground">在事件进入通知前按资源支持的过滤函数筛选。</p>
              </div>
              <Button size="sm" type="button" :disabled="saveLoading || !selectedSource || !canAddFilter" @click="addFilter">
                <PlusIcon class="size-4" />
                添加过滤器
              </Button>
            </div>
            <div class="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground" v-if="!values.input.filters?.length">
              暂无过滤器
            </div>
            <div class="grid gap-3 rounded-md border p-3" v-for="(filter, index) in values.input.filters" :key="`filter-${index}`">
              <div class="flex gap-3">
                <div class="grid min-w-0 flex-1 gap-2">
                  <Label>过滤函数</Label>
                  <UniversalSelect
                    placeholder="请选择过滤器"
                    :disabled="saveLoading"
                    :model-value="optionFromValue(filter.name, ruleOptions(values.input.filters, supportedFilters))"
                    :options="ruleOptions(values.input.filters, supportedFilters)"
                    @update:model-value="(option) => onRuleChange('filters', index, option as AlertOption | null)" />
                </div>
                <Button size="icon" type="button" variant="ghost" :disabled="saveLoading" @click="removeRule('filters', index)">
                  <XIcon class="size-4" />
                </Button>
              </div>
              <div class="flex items-center gap-2">
                <Switch :model-value="filter.effect !== 'exclude'" :disabled="saveLoading" @update:model-value="setRuleEffect(filter, $event)" />
                <span class="text-sm text-muted-foreground">{{ effectLabel(filter.effect) }}</span>
              </div>
              <div class="grid gap-3 md:grid-cols-2" v-if="supportedRuleByName(filter.name, supportedFilters)?.arguments?.length">
                <div class="grid gap-2" v-for="argument in supportedRuleByName(filter.name, supportedFilters)?.arguments" :key="argument">
                  <Label>{{ argument }}</Label>
                  <Input
                    placeholder="多个值用英文逗号分隔"
                    :disabled="saveLoading"
                    :model-value="ruleArgumentText(filter, argument)"
                    @update:model-value="(input) => updateRuleArgument(filter, argument, String(input))" />
                </div>
              </div>
            </div>
          </section>

          <section class="grid gap-3 rounded-md border p-4" v-if="showTriggers">
            <div class="flex items-start justify-between gap-3">
              <div>
                <h3 class="text-sm font-medium">触发器</h3>
                <p class="text-xs text-muted-foreground">选择满足过滤后会触发通知的事件动作。</p>
              </div>
              <Button size="sm" type="button" :disabled="saveLoading || !selectedSource || !canAddAction" @click="addAction">
                <PlusIcon class="size-4" />
                添加触发器
              </Button>
            </div>
            <div class="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground" v-if="!values.input.actions?.length">
              暂无触发器
            </div>
            <div class="grid gap-3 rounded-md border p-3" v-for="(action, index) in values.input.actions" :key="`action-${index}`">
              <div class="flex gap-3">
                <div class="grid min-w-0 flex-1 gap-2">
                  <Label>触发函数</Label>
                  <UniversalSelect
                    placeholder="请选择触发器"
                    :disabled="saveLoading"
                    :model-value="optionFromValue(action.name, ruleOptions(values.input.actions, supportedActions))"
                    :options="ruleOptions(values.input.actions, supportedActions)"
                    @update:model-value="(option) => onRuleChange('actions', index, option as AlertOption | null)" />
                </div>
                <Button size="icon" type="button" variant="ghost" :disabled="saveLoading" @click="removeRule('actions', index)">
                  <XIcon class="size-4" />
                </Button>
              </div>
              <div class="flex items-center gap-2">
                <Switch :model-value="action.effect !== 'exclude'" :disabled="saveLoading" @update:model-value="setRuleEffect(action, $event)" />
                <span class="text-sm text-muted-foreground">{{ effectLabel(action.effect) }}</span>
              </div>
              <div class="grid gap-3 md:grid-cols-2" v-if="supportedRuleByName(action.name, supportedActions)?.arguments?.length">
                <div class="grid gap-2" v-for="argument in supportedRuleByName(action.name, supportedActions)?.arguments" :key="argument">
                  <Label>{{ argument }}</Label>
                  <Input
                    placeholder="多个值用英文逗号分隔"
                    :disabled="saveLoading"
                    :model-value="ruleArgumentText(action, argument)"
                    @update:model-value="(input) => updateRuleArgument(action, argument, String(input))" />
                </div>
              </div>
            </div>
          </section>

          <section class="grid gap-4 rounded-md border p-4">
            <div class="flex items-start justify-between gap-3">
              <div>
                <h3 class="text-sm font-medium">目的地</h3>
                <p class="text-xs text-muted-foreground">选择内部订阅对象或外部 Webhook/邮件通道，并配置超时与下游通知。</p>
              </div>
              <div class="flex gap-2">
                <Button size="sm" type="button" variant="outline" :disabled="saveLoading || !selectedSource" @click="testDestinations">测试目的地</Button>
                <Button size="sm" type="button" :disabled="saveLoading || !selectedSource" @click="addDestination">
                  <PlusIcon class="size-4" />
                  添加目的地
                </Button>
              </div>
            </div>

            <div class="grid gap-4 md:grid-cols-2">
              <div class="grid gap-2">
                <Label>连接超时（秒）</Label>
                <Input min="1" type="number" v-model.number="values.timeout" :disabled="saveLoading" />
              </div>
              <div class="grid gap-2">
                <Label>读取超时（秒）</Label>
                <Input min="1" type="number" v-model.number="values.readTimeout" :disabled="saveLoading" />
              </div>
            </div>

            <div class="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground" v-if="!values.destinations.length">暂无目的地</div>
            <div class="grid gap-4 rounded-md border p-3" v-for="(destination, index) in values.destinations" :key="`destination-${index}`">
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-2">
                  <Badge variant="outline">目的地 {{ index + 1 }}</Badge>
                  <span class="text-sm text-muted-foreground">{{ destinationTypeLabel(destination.destinationType) }}</span>
                </div>
                <Button size="icon" type="button" variant="ghost" :disabled="saveLoading" @click="removeDestination(index)">
                  <Trash2Icon class="size-4 text-destructive" />
                </Button>
              </div>

              <div class="grid gap-4 md:grid-cols-2">
                <div class="grid gap-2">
                  <Label>目的地类型</Label>
                  <UniversalSelect
                    placeholder="请选择目的地"
                    :disabled="saveLoading"
                    :model-value="optionFromValue(destination.destinationType, destinationOptions())"
                    :options="destinationOptions()"
                    @update:model-value="(option) => onDestinationTypeChange(destination, option as AlertOption | null)" />
                </div>
                <div class="grid gap-2" v-if="isInternalDestination(destination.destinationType)">
                  <Label>通知方式</Label>
                  <UniversalSelect
                    placeholder="请选择通知方式"
                    :disabled="saveLoading"
                    :model-value="optionFromValue(destination.type, subscriptionTypeOptions)"
                    :options="subscriptionTypeOptions"
                    @update:model-value="(option) => onInternalTypeChange(destination, option as AlertOption<SubscriptionType> | null)" />
                </div>
              </div>

              <div
                class="grid gap-2"
                v-if="destination.type === 'Email' || destination.destinationType === 'Email' || destination.category === 'Teams' || destination.category === 'Users'">
                <Label>接收人</Label>
                <Input
                  placeholder="多个邮箱、用户或团队名称用英文逗号分隔"
                  :disabled="saveLoading"
                  :model-value="destination.config?.receivers?.join(', ') ?? ''"
                  @update:model-value="(input) => setReceivers(destination, String(input))" />
              </div>

              <div class="grid gap-4" v-if="['Slack', 'MsTeams', 'GChat', 'Webhook'].includes(String(destination.destinationType))">
                <div class="grid gap-2">
                  <Label>Endpoint URL</Label>
                  <Input v-model="destination.config!.endpoint" :disabled="saveLoading" :placeholder="endpointPlaceholder(destination.destinationType)" />
                </div>

                <details class="rounded-md border p-3">
                  <summary class="cursor-pointer text-sm font-medium">高级配置</summary>
                  <div class="mt-4 grid gap-4">
                    <div class="grid gap-2">
                      <Label>认证类型</Label>
                      <UniversalSelect
                        placeholder="请选择认证类型"
                        :disabled="saveLoading"
                        :model-value="optionFromValue(destination.config?.authType?.type, authTypeOptions)"
                        :options="authTypeOptions"
                        @update:model-value="(option) => (destination.config!.authType = { type: singleOptionValue(option as AlertOption | null) as AlertAuthType || 'none' })" />
                    </div>
                    <div class="grid gap-2" v-if="destination.config?.authType?.type === 'bearer'">
                      <Label>Secret Key</Label>
                      <Input placeholder="secret key" type="password" v-model="destination.config.authType.secretKey" :disabled="saveLoading" />
                    </div>
                    <div class="grid gap-4 md:grid-cols-2" v-if="destination.config?.authType?.type === 'oauth2'">
                      <div class="grid gap-2 md:col-span-2">
                        <Label>Token URL</Label>
                        <Input :placeholder="urlPlaceholder" v-model="destination.config.authType.tokenUrl" :disabled="saveLoading" />
                      </div>
                      <div class="grid gap-2">
                        <Label>Client ID</Label>
                        <Input type="password" v-model="destination.config.authType.clientId" :disabled="saveLoading" />
                      </div>
                      <div class="grid gap-2">
                        <Label>Client Secret</Label>
                        <Input type="password" v-model="destination.config.authType.clientSecret" :disabled="saveLoading" />
                      </div>
                      <div class="grid gap-2 md:col-span-2">
                        <Label>Scope</Label>
                        <Input placeholder="可选" v-model="destination.config.authType.scope" :disabled="saveLoading" />
                      </div>
                    </div>

                    <div class="grid gap-2">
                      <div class="flex items-center justify-between">
                        <Label>Headers</Label>
                        <Button size="sm" type="button" variant="outline" :disabled="saveLoading" @click="addKeyValue(destination, 'headers')"
                          >添加 Header</Button
                        >
                      </div>
                      <div
                        class="grid gap-2 md:grid-cols-[1fr_1fr_auto]"
                        v-for="(row, rowIndex) in keyValueRows(destination, 'headers')"
                        :key="`header-${rowIndex}`">
                        <Input placeholder="Key" v-model="row.key" :disabled="saveLoading" />
                        <Input placeholder="Value" v-model="row.value" :disabled="saveLoading" />
                        <Button size="icon" type="button" variant="ghost" :disabled="saveLoading" @click="removeKeyValue(destination, 'headers', rowIndex)">
                          <XIcon class="size-4" />
                        </Button>
                      </div>
                    </div>

                    <div class="grid gap-2">
                      <div class="flex items-center justify-between">
                        <Label>Query Params</Label>
                        <Button size="sm" type="button" variant="outline" :disabled="saveLoading" @click="addKeyValue(destination, 'queryParams')"
                          >添加参数</Button
                        >
                      </div>
                      <div
                        class="grid gap-2 md:grid-cols-[1fr_1fr_auto]"
                        v-for="(row, rowIndex) in keyValueRows(destination, 'queryParams')"
                        :key="`query-${rowIndex}`">
                        <Input placeholder="Key" v-model="row.key" :disabled="saveLoading" />
                        <Input placeholder="Value" v-model="row.value" :disabled="saveLoading" />
                        <Button size="icon" type="button" variant="ghost" :disabled="saveLoading" @click="removeKeyValue(destination, 'queryParams', rowIndex)">
                          <XIcon class="size-4" />
                        </Button>
                      </div>
                    </div>

                    <div class="grid gap-2">
                      <Label>HTTP Method</Label>
                      <UniversalSelect
                        placeholder="请选择 HTTP Method"
                        :disabled="saveLoading"
                        :model-value="optionFromValue(destination.config?.httpMethod, httpMethodOptions)"
                        :options="httpMethodOptions"
                        @update:model-value="(option) => (destination.config!.httpMethod = singleOptionValue(option as AlertOption | null) as AlertHttpMethod || 'POST')" />
                    </div>
                  </div>
                </details>
              </div>

              <Alert class="border-amber-200 bg-amber-50 text-amber-900" v-if="isInternalDestination(destination.destinationType) && destination.type">
                <AlertDescription>
                  内部目的地会把事件发送给 {{ destinationTypeLabel(destination.destinationType) }} 的 {{ destinationTypeLabel(destination.type) }} 通道。
                </AlertDescription>
              </Alert>

              <div class="grid gap-3 rounded-md bg-muted/30 p-3">
                <div class="flex items-center gap-2">
                  <Switch
                    :model-value="destination.notifyDownstream === true"
                    :disabled="saveLoading"
                    @update:model-value="setNotifyDownstream(destination, $event)" />
                  <span class="text-sm">通知下游资产</span>
                </div>
                <div class="grid gap-2" v-if="destination.notifyDownstream">
                  <Label>下游深度</Label>
                  <Input min="1" type="number" v-model.number="destination.downstreamDepth" :disabled="saveLoading" />
                </div>
              </div>
            </div>
          </section>
        </div>
      </div>

      <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
        <Button type="button" variant="outline" :disabled="saveLoading" @click="closeDialog">取消</Button>
        <Button type="button" :disabled="saveLoading || functionsLoading" @click="saveAlert">
          <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
          {{ isEdit ? "保存" : "创建" }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
