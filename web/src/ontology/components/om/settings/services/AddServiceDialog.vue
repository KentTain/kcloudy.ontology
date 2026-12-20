<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[84vh] min-h-[84vh] max-w-5xl flex-col gap-0 p-0 sm:max-w-5xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>添加新服务</DialogTitle>
        <DialogDescription> 选择连接器、配置服务基础信息和连接参数，然后创建真实 OpenMetadata 服务。 </DialogDescription>
      </DialogHeader>

      <div class="flex min-h-0 flex-1 overflow-hidden">
        <aside class="w-64 shrink-0 border-r bg-muted/10 px-6 py-5">
          <Steps orientation="vertical" :steps="steps" :model-value="step" />
        </aside>

        <div class="flex min-h-0 flex-1 flex-col">
          <div class="flex min-h-0 flex-1 flex-col overflow-hidden py-0">
            <section class="flex min-h-0 flex-1 flex-col overflow-hidden" v-if="step === 1">
              <div class="flex shrink-0 items-center gap-3 border-b p-4 px-5">
                <div class="grid gap-2">
                  <Select
                    placeholder="请选择服务类别"
                    search-placeholder="搜索服务类别"
                    trigger-class="h-9 w-58"
                    :model-value="form.serviceCategory"
                    :options="categorySelectOptions"
                    @update:model-value="handleCategorySelect" />
                  <p class="text-xs text-destructive" v-if="errors.serviceCategory">{{ errors.serviceCategory }}</p>
                </div>
                <div class="grid gap-2">
                  <Input class="w-58" placeholder="输入连接器名称" v-model="connectorSearch" />
                </div>
              </div>

              <div class="min-h-0 flex-1 overflow-y-auto px-5 pt-4 pb-5" v-if="filteredConnectors.length">
                <div class="grid content-start gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  <button
                    class="flex min-h-18 items-center gap-3 rounded-md border p-3 text-left transition hover:bg-muted/40"
                    type="button"
                    v-for="connector in filteredConnectors"
                    :key="connector.value"
                    :class="form.serviceType === connector.value ? 'border-primary bg-primary/5' : 'bg-background'"
                    @click="selectConnector(connector.value)">
                    <img alt="" class="size-8 shrink-0 rounded" v-if="getServiceIconSrc(connector.value)" :src="getServiceIconSrc(connector.value)" />
                    <PlugIcon class="size-8 shrink-0 text-muted-foreground" v-else />
                    <span class="min-w-0 flex-1 space-y-1">
                      <span class="flex items-center gap-2">
                        <span class="truncate text-sm font-medium">{{ connector.label }}</span>
                        <Badge class="h-5" variant="secondary" v-if="connector.beta">Beta</Badge>
                        <span
                          class="ml-auto shrink-0 text-xs text-muted-foreground"
                          :title="unavailableHint(connector.value)"
                          v-if="!isConnectorReady(connector.value, ledgerConnectors)">暂不可用</span>
                        <ConnectorStatusBadge
                          v-else-if="!connector.value.startsWith('Custom')"
                          class="ml-auto shrink-0"
                          :connector="connectorNameForServiceType(connector.value)"
                          :connectors="ledgerConnectors" />
                      </span>
                      <span class="line-clamp-2 text-xs text-muted-foreground">
                        {{ connector.description || `${connector.label} 连接器` }}
                      </span>
                    </span>
                  </button>
                </div>
              </div>

              <div class="flex flex-1 items-center justify-center rounded-md border border-dashed py-8 text-center text-sm text-muted-foreground px-4 m-5" v-else>
                当前类别暂无匹配连接器
              </div>
              <p class="shrink-0 text-xs text-destructive px-5 pb-4" v-if="errors.serviceType">{{ errors.serviceType }}</p>
            </section>

            <section class="flex min-h-0 flex-1 flex-col items-center gap-5 overflow-auto px-5 pb-5" v-else-if="step === 2">
              <div class="grid max-w-3xl gap-5 w-full mt-4">
                <div class="grid gap-2">
                  <Label><span class="text-destructive">*</span> 名称</Label>
                  <Input placeholder="例如 production_mysql" v-model.trim="form.name" :disabled="saveLoading" />
                  <p class="text-xs text-muted-foreground">可使用字母、数字、下划线、点和短横线，且必须以字母或下划线开头。</p>
                  <p class="text-xs text-muted-foreground" v-if="nameChecking">正在校验名称...</p>
                  <p class="text-xs text-destructive" v-if="errors.name">{{ errors.name }}</p>
                </div>
                <div class="grid gap-2">
                  <Label>描述</Label>
                  <Textarea class="min-h-28" placeholder="说明该服务的用途、范围或负责人信息" v-model="form.description" />
                </div>
              </div>
            </section>

            <section class="flex min-h-0 flex-1 flex-col items-center gap-5 overflow-auto px-5 pb-5" v-else-if="step === 3">
              <div class="grid w-full max-w-3xl gap-5 mt-4">
                <ConnectionSchemaForm
                  v-model="form.connectionConfig"
                  :errors="connectionErrors"
                  :service-category="form.serviceCategory"
                  :service-type="form.serviceType" />

                <TestConnectionDialog
                  :connection-config="testConnectionConfig"
                  :disabled="saveLoading"
                  :service-category="form.serviceCategory"
                  :service-saved="false"
                  :service-name="form.name"
                  :service-type="form.serviceType"
                  :validate="validateStepThree" />
              </div>
            </section>

            <section class="grid min-h-0 flex-1 gap-5 overflow-auto p-5 pb-5" v-else>
              <div
                class="rounded-md border border-amber-200 bg-amber-50/60 px-4 py-3 text-sm"
                data-testid="duplicate-connection-warning"
                v-if="duplicateServices.length">
                <p class="flex items-center gap-2 font-medium text-amber-700">
                  <AlertTriangleIcon class="size-4 shrink-0" />
                  已存在使用相同连接的服务
                </p>
                <ul class="mt-1.5 space-y-0.5 pl-6 text-amber-700/90">
                  <li data-testid="duplicate-connection-item" v-for="service in duplicateServices" :key="service.id">
                    {{ service.displayName || service.name }}
                    <span class="text-xs text-amber-700/70" v-if="service.displayName">（{{ service.name }}）</span>
                  </li>
                </ul>
                <p class="mt-1.5 pl-6 text-xs text-amber-700/80">
                  同端点与库级标识即视为同一连接（凭据与过滤规则不参与比对）；如需为不同凭据或过滤范围单独建服务，可继续保存。
                </p>
              </div>
              <div class="grid gap-4" v-if="filterFields.length">
                <div class="grid gap-4 rounded-md border p-4" v-for="field in filterFields" :key="field.label">
                  <div>
                    <h3 class="text-sm font-medium">{{ field.label }} 过滤器</h3>
                  </div>
                  <div class="grid gap-4 md:grid-cols-1">
                    <div class="grid gap-2">
                      <Label class="text-sm font-normal">包含正则</Label>
                      <CustomTagInput
                        clearable
                        placeholder="输入包含规则后按回车"
                        value-format="array"
                        :allow-duplicate="false"
                        :disabled="saveLoading"
                        :model-value="form.filters[field.includeKey] ?? []"
                        @update:model-value="(value) => setFilterValue(field.includeKey, value)" />
                    </div>
                    <div class="grid gap-2">
                      <Label class="text-sm font-normal">排除正则</Label>
                      <CustomTagInput
                        clearable
                        placeholder="输入排除规则后按回车"
                        value-format="array"
                        :allow-duplicate="false"
                        :disabled="saveLoading"
                        :model-value="form.filters[field.excludeKey] ?? []"
                        @update:model-value="(value) => setFilterValue(field.excludeKey, value)" />
                    </div>
                  </div>
                </div>
              </div>
              <div class="rounded-md border border-dashed px-4 py-8 text-center text-sm text-muted-foreground" v-else>
                当前连接器暂无可配置默认过滤项，可以直接保存服务。
              </div>
            </section>
          </div>

          <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
            <Button type="button" variant="outline" :disabled="saveLoading" @click="handleCancel">取消</Button>
            <Button type="button" variant="outline" v-if="step > 1" :disabled="saveLoading" @click="step -= 1">上一步</Button>
            <Button type="button" v-if="step < 4" :disabled="saveLoading || nameChecking" @click="handleNext">
              <Loader2Icon class="size-4 animate-spin" v-if="nameChecking" />
              下一步
            </Button>
            <Button type="button" v-else :disabled="saveLoading" @click="saveService">
              <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
              保存
            </Button>
          </DialogFooter>
        </div>
      </div>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/correctness/noUnusedVariables: Vue SFC template bindings are consumed by the Vue compiler.
import { AlertTriangleIcon, Loader2Icon, PlugIcon } from "lucide-vue-next";
import { computed, reactive, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Select, Steps } from "@/components";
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
import { Textarea } from "@/components/ui/textarea";
import {
  ApiError,
  metadataClient,
  type ServiceCategory,
  type ServiceEntity,
} from "@/ontology/api/om";
import ConnectorStatusBadge from "@/ontology/components/catalog/ConnectorStatusBadge.vue";
import CustomTagInput from "@/ontology/components/om/common/custom-tag-input/CustomTagInput.vue";
import { getServiceIconSrc } from "@/ontology/components/om/service-icon-utils";
import ConnectionSchemaForm from "./ConnectionSchemaForm.vue";
import { connectionIdentity } from "./connection-identity";
import {
  getConnectionSchema,
  getSchemaDefaultData,
  validateConnectionData,
} from "./connection-schema-utils";
import {
  entityNameIsValid,
  type FilterFieldDefinition,
  getFilterFields,
  getServiceCategoryOption,
  serviceCategoryOptions,
  serviceTypeOptions,
} from "./services-options";
import TestConnectionDialog from "./TestConnectionDialog.vue";
import {
  connectorNameForServiceType,
  isConnectorReady,
  statusFor,
  useConnectorLedger,
} from "./use-connector-ledger";

const props = defineProps<{
  currentServiceCategory: ServiceCategory;
  open: boolean;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  success: [];
}>();

interface SelectOption {
  label: string;
  value: string;
}

type TagInputValue = string[] | string;

const steps = [
  { title: "选择服务类型", description: "连接器类型" },
  { title: "配置服务", description: "名称与描述" },
  { title: "连接详情", description: "连接参数" },
  { title: "默认过滤器", description: "默认过滤规则" },
];

const step = ref(1);
const saveLoading = ref(false);
const nameChecking = ref(false);
const connectorSearch = ref("");
const duplicateServices = ref<ServiceEntity[]>([]);
const errors = reactive<Record<string, string>>({});
const connectionErrors = ref<Record<string, string>>({});
const form = reactive<{
  connectionConfig: Record<string, unknown>;
  description: string;
  filters: Record<string, string[]>;
  name: string;
  serviceCategory: ServiceCategory;
  serviceType: string;
}>({
  connectionConfig: {},
  description: "",
  filters: {},
  name: "",
  serviceCategory: props.currentServiceCategory,
  serviceType: "",
});

const categorySelectOptions = computed<SelectOption[]>(() =>
  serviceCategoryOptions
    .filter((option) => option.serviceCategory)
    .map((option) => ({
      label: option.title,
      value: option.serviceCategory ?? "",
    }))
);

const connectors = computed(() => serviceTypeOptions(form.serviceCategory));
const { connectors: ledgerConnectors } = useConnectorLedger();

function unavailableHint(serviceType: string) {
  const status = statusFor(serviceType);
  if (status?.missingDeps?.length) {
    return `缺少依赖：${status.missingDeps.join("、")}`;
  }
  return "该连接器暂未开放接入，可使用 Custom 通用连接器";
}
const filteredConnectors = computed(() => {
  const query = connectorSearch.value.trim().toLowerCase();
  const list = query
    ? connectors.value.filter((connector) =>
        `${connector.label} ${connector.value}`.toLowerCase().includes(query)
      )
    : [...connectors.value];
  // 就绪连接器排前，暂不可用的排后（仍可选）
  return list.sort(
    (a, b) =>
      Number(isConnectorReady(b.value, ledgerConnectors.value)) -
      Number(isConnectorReady(a.value, ledgerConnectors.value))
  );
});
const filterFields = computed<FilterFieldDefinition[]>(() => getFilterFields(form.serviceCategory));
const testConnectionConfig = computed(() => buildConnectionConfig());

watch(
  () => props.open,
  (open) => {
    if (open) {
      resetForm(props.currentServiceCategory);
    }
  }
);

watch(
  () => props.currentServiceCategory,
  (value) => {
    if (!props.open) {
      form.serviceCategory = value;
    }
  }
);

function resetForm(serviceCategory: ServiceCategory) {
  step.value = 1;
  saveLoading.value = false;
  nameChecking.value = false;
  connectorSearch.value = "";
  duplicateServices.value = [];
  clearErrors();
  form.serviceCategory = serviceCategory;
  form.serviceType = "";
  form.name = "";
  form.description = "";
  form.connectionConfig = {};
  connectionErrors.value = {};
  form.filters = {};
}

function handleOpenChange(value: boolean) {
  if (saveLoading.value) {
    return;
  }
  emit("update:open", value);
}

function handleCancel() {
  emit("update:open", false);
}

function handleCategorySelect(value: string | number | null) {
  if (!value) {
    return;
  }
  form.serviceCategory = String(value) as ServiceCategory;
  form.serviceType = "";
  form.name = "";
  form.description = "";
  form.connectionConfig = {};
  form.filters = {};
  connectionErrors.value = {};
  connectorSearch.value = "";
  clearErrors();
}

function selectConnector(serviceType: string) {
  form.serviceType = serviceType;
  form.connectionConfig = {};
  form.filters = {};
  connectionErrors.value = {};
  const schema = getConnectionSchema(form.serviceCategory, serviceType);
  form.connectionConfig = getSchemaDefaultData(schema);
  delete errors.serviceType;
}

function clearErrors() {
  for (const key of Object.keys(errors)) {
    delete errors[key];
  }
}

async function handleNext() {
  if (step.value === 1 && !validateStepOne()) {
    return;
  }

  if (step.value === 2) {
    const valid = await validateStepTwo();
    if (!valid) {
      return;
    }
  }

  if (step.value === 3 && !validateStepThree()) {
    return;
  }

  if (step.value === 3) {
    await checkDuplicateConnection();
  }

  step.value += 1;
}

function validateStepOne() {
  delete errors.serviceCategory;
  delete errors.serviceType;

  if (!form.serviceCategory) {
    errors.serviceCategory = "请选择服务类别";
  }
  if (!form.serviceType) {
    errors.serviceType = "请选择连接器";
  }

  return !errors.serviceCategory && !errors.serviceType;
}

async function validateStepTwo() {
  const nameValid = validateNameFormat();
  if (!nameValid) {
    return false;
  }

  return validateName();
}

function validateNameFormat() {
  delete errors.name;
  if (!form.name) {
    errors.name = "请输入服务名称";
    return false;
  }
  if (!entityNameIsValid(form.name)) {
    errors.name = "名称格式不符合 OpenMetadata 实体名称规则";
    return false;
  }
  return true;
}

async function validateName() {
  if (!validateNameFormat()) {
    return false;
  }

  nameChecking.value = true;
  try {
    await metadataClient.api.settingsServices.getServiceByFqn(form.serviceCategory, form.name);
    errors.name = "名称已存在";
    return false;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      delete errors.name;
      return true;
    }
    errors.name = error instanceof Error ? error.message : "名称唯一性校验失败";
    return false;
  } finally {
    nameChecking.value = false;
  }
}

function validateStepThree() {
  for (const key of Object.keys(errors)) {
    if (key.startsWith("connection.")) {
      delete errors[key];
    }
  }

  connectionErrors.value = validateConnectionData(
    form.serviceCategory,
    form.serviceType,
    form.connectionConfig
  );

  return Object.keys(connectionErrors.value).length === 0;
}

/** 连接查重：命中同 identity 的服务仅警告、不阻断创建（判定口径见 connection-identity） */
async function checkDuplicateConnection() {
  duplicateServices.value = [];
  const identity = connectionIdentity(form.serviceType, buildConnectionConfig());
  if (!identity) {
    return;
  }
  try {
    const existing = await listExistingServices();
    duplicateServices.value = existing.filter(
      (service) =>
        service.connection?.config &&
        connectionIdentity(service.serviceType, service.connection.config) === identity
    );
  } catch {
    // 查重失败不阻塞创建流程
  }
}

async function listExistingServices(): Promise<ServiceEntity[]> {
  const services: ServiceEntity[] = [];
  let after: string | undefined;
  for (let page = 0; page < 10; page += 1) {
    const response = await metadataClient.api.settingsServices.listServices({
      after,
      limit: 100,
      serviceCategory: form.serviceCategory,
    });
    services.push(...(response.data ?? []));
    after = response.paging?.after;
    if (!after) {
      break;
    }
  }
  return services;
}

async function saveService() {
  if (!validateStepThree()) {
    step.value = 3;
    return;
  }

  saveLoading.value = true;
  try {
    const service = await metadataClient.api.settingsServices.createService(form.serviceCategory, {
      connection: {
        config: buildConnectionConfig(),
      },
      description: cleanString(form.description),
      name: form.name,
      serviceType: form.serviceType,
    });

    // Auto Pilot trigger is intentionally left as an integration point until the
    // current project exposes the application orchestration API.
    toast.success(`服务 ${service.displayName || service.name} 已创建`);
    emit("update:open", false);
    emit("success");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "创建服务失败");
  } finally {
    saveLoading.value = false;
  }
}

function buildConnectionConfig() {
  const config: Record<string, unknown> = { type: form.serviceType };

  for (const [key, value] of Object.entries(form.connectionConfig)) {
    if (value !== undefined) {
      config[key] = value;
    }
  }

  for (const [key, value] of Object.entries(form.filters)) {
    const patterns = normalizePatterns(value);
    if (patterns.length) {
      setDottedValue(config, key, patterns);
    }
  }

  return removeEmptyValues(config);
}

function setFilterValue(key: string, value: TagInputValue) {
  form.filters[key] = normalizePatterns(value);
}

function normalizePatterns(value: unknown) {
  if (Array.isArray(value)) {
    return value.map((item) => String(item).trim()).filter(Boolean);
  }
  return String(value ?? "")
    .split(/[\n,]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function setDottedValue(target: Record<string, unknown>, path: string, value: unknown) {
  const parts = path.split(".");
  let cursor = target;

  for (const part of parts.slice(0, -1)) {
    if (!cursor[part] || typeof cursor[part] !== "object") {
      cursor[part] = {};
    }
    cursor = cursor[part] as Record<string, unknown>;
  }

  cursor[parts.at(-1) ?? path] = value;
}

function removeEmptyValues(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return {};
  }

  const output: Record<string, unknown> = {};
  for (const [key, child] of Object.entries(value)) {
    if (child === undefined || child === null || child === "") {
      continue;
    }
    if (Array.isArray(child)) {
      if (child.length) {
        output[key] = child;
      }
      continue;
    }
    if (typeof child === "object") {
      const cleaned = removeEmptyValues(child);
      if (Object.keys(cleaned).length) {
        output[key] = cleaned;
      }
      continue;
    }
    output[key] = child;
  }

  return output;
}

function cleanString(value: string) {
  const trimmed = value.trim();
  return trimmed || undefined;
}

function currentCategoryTitle() {
  return getServiceCategoryOption(
    serviceCategoryOptions.find((option) => option.serviceCategory === form.serviceCategory)?.tab ??
      "databases"
  )?.title;
}

void currentCategoryTitle;
</script>
