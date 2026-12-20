<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[82vh] min-h-[82vh] max-w-4xl flex-col gap-0 p-0 sm:max-w-4xl" z-index="60">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>编辑连接</DialogTitle>
        <DialogDescription> {{ serviceTitle }} 的连接参数和默认过滤器。 </DialogDescription>
      </DialogHeader>

      <div class="flex min-h-0 flex-1 overflow-hidden">
        <aside class="w-56 shrink-0 border-r bg-muted/10 px-6 py-5">
          <Steps orientation="vertical" clickable :steps="steps" :model-value="step" @select="goToStep" />
        </aside>

        <div class="flex min-h-0 flex-1 flex-col">
          <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
            <section class="mx-auto grid w-full max-w-3xl gap-5" v-if="step === 1">
              <div class="flex items-center gap-3 rounded-md border bg-muted/20 px-4 py-3">
                <img alt="" class="size-8 shrink-0 rounded" v-if="getServiceIconSrc(serviceType)" :src="getServiceIconSrc(serviceType)" />
                <PlugIcon class="size-8 shrink-0 text-muted-foreground" v-else />
                <div class="min-w-0">
                  <p class="truncate text-sm font-medium">{{ serviceType || "未知连接器" }}</p>
                  <p class="truncate text-xs text-muted-foreground">{{ serviceName }}</p>
                </div>
              </div>

              <ConnectionSchemaForm v-model="connectionConfig" :errors="connectionErrors" :service-category="serviceCategory" :service-type="serviceType" />

              <div class="grid gap-2">
                <Label class="text-sm font-normal">执行凭证 PAT</Label>
                <Input
                  type="password"
                  autocomplete="new-password"
                  :disabled="saveLoading"
                  :model-value="botPatInput"
                  :placeholder="hasBotPat ? '已配置执行凭证，留空保持不变' : '粘贴服务账号 PAT（可选）'"
                  @update:model-value="(value) => handleBotPatInput(value)" />
                <p class="text-xs text-muted-foreground">
                  本服务下采集代理与质量测试访问平台 API 所需的服务账号凭证，在
                  <RouterLink class="text-primary underline-offset-2 hover:underline" to="/iam/bots">系统管理 · 服务账号</RouterLink>
                  签发（明文仅签发时返回一次）。留空保持现有凭证不变。
                </p>
              </div>

              <TestConnectionDialog
                :connection-config="testConnectionConfig"
                :disabled="saveLoading || !canEditConnection"
                :service-category="serviceCategory"
                :service-saved="false"
                :service-name="serviceName"
                :service-type="serviceType"
                :validate="validateConnectionStep" />
            </section>

            <section class="grid gap-4" v-else>
              <div class="grid gap-4" v-if="filterFields.length">
                <div class="grid gap-4 rounded-md border p-4" v-for="field in filterFields" :key="field.label">
                  <div class="">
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
                        :disabled="saveLoading || !canEditConnection"
                        :model-value="filters[field.includeKey] ?? []"
                        @update:model-value="(value) => setFilterValue(field.includeKey, value)" />
                    </div>
                    <div class="grid gap-2">
                      <Label class="text-sm font-normal">排除正则</Label>
                      <CustomTagInput
                        clearable
                        placeholder="输入排除规则后按回车"
                        value-format="array"
                        :allow-duplicate="false"
                        :disabled="saveLoading || !canEditConnection"
                        :model-value="filters[field.excludeKey] ?? []"
                        @update:model-value="(value) => setFilterValue(field.excludeKey, value)" />
                    </div>
                  </div>
                </div>
              </div>
              <div class="rounded-md border border-dashed px-4 py-8 text-center text-sm text-muted-foreground" v-else>当前连接器暂无可配置默认过滤项。</div>
            </section>
          </div>

          <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
            <Button type="button" variant="outline" :disabled="saveLoading" @click="handleCancel">取消</Button>
            <Button type="button" variant="outline" v-if="step > 1" :disabled="saveLoading" @click="step -= 1">上一步</Button>
            <Button type="button" v-if="step < lastStepValue" :disabled="saveLoading" @click="handleNext"> 下一步 </Button>
            <Button type="button" v-else :disabled="saveLoading || !canEditConnection" @click="saveConnection">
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
import { Loader2Icon, PlugIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Steps } from "@/components";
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
import {
  type JsonPatchOperation,
  metadataClient,
  type ServiceCategory,
  type ServiceEntity,
  type ServicePatchPayload,
} from "@/ontology/api/om";
import CustomTagInput from "@/ontology/components/om/common/custom-tag-input/CustomTagInput.vue";
import { getServiceIconSrc } from "@/ontology/components/om/service-icon-utils";
import ConnectionSchemaForm from "../../ConnectionSchemaForm.vue";
import { validateConnectionData } from "../../connection-schema-utils";
import { getFilterFields } from "../../services-options";
import TestConnectionDialog from "../../TestConnectionDialog.vue";
import { serviceDisplayName } from "../service-detail/service-detail-utils";
import type { ServiceDetailPermissions } from "../service-permissions";
import {
  buildEditableConnectionConfig,
  stripConnectionFilterPatterns,
} from "./connection-config-utils";

type TagInputValue = string[] | string;

const props = withDefaults(
  defineProps<{
    open: boolean;
    permissions: ServiceDetailPermissions;
    service: ServiceEntity;
    serviceCategory?: ServiceCategory;
  }>(),
  {
    serviceCategory: "databaseServices",
  }
);

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [service: ServiceEntity];
}>();

const steps = [
  { title: "连接详情", description: "连接参数" },
  { title: "默认过滤器", description: "采集范围" },
];
const lastStepValue = steps.length;

const step = ref(1);
const saveLoading = ref(false);
const connectionErrors = ref<Record<string, string>>({});
const connectionConfig = ref<Record<string, unknown>>({});
const filters = ref<Record<string, string[]>>({});
/** 服务连接执行凭证：输入框值 + 用户是否触碰过（区分「未动=保留」与「清空=移除」） */
const botPatInput = ref("");
const botPatDirty = ref(false);
const hasBotPat = ref(false);

const serviceType = computed(() => props.service.serviceType || "");
const serviceName = computed(() => props.service.fullyQualifiedName || props.service.name);
const serviceTitle = computed(() => serviceDisplayName(props.service));
const canEditConnection = computed(() => props.permissions.edit && !props.service.deleted);
const filterFields = computed(() => getFilterFields(props.serviceCategory));
const filterPatternKeys = computed<string[]>(() => [
  ...new Set(
    filterFields.value
      .flatMap(({ excludeKey, includeKey }) => [excludeKey, includeKey])
      .map((key) => key.split(".").at(0))
      .filter((key): key is string => Boolean(key))
  ),
]);
const testConnectionConfig = computed(() => buildConnectionConfig());

watch(
  () => [props.open, props.service.id, props.service.connection?.config],
  ([open]) => {
    if (open) {
      resetDialog();
    }
  },
  { immediate: true }
);

function resetDialog() {
  step.value = 1;
  saveLoading.value = false;
  connectionErrors.value = {};
  botPatInput.value = "";
  botPatDirty.value = false;
  const config = cloneRecord(props.service.connection?.config ?? {});
  connectionConfig.value = stripConnectionFilterPatterns(config, filterPatternKeys.value);
  filters.value = readFilters(config);
  void loadCredentialStatus();
}

async function loadCredentialStatus() {
  hasBotPat.value = false;
  try {
    const result = await metadataClient.api.settingsServices.getServiceCredentialStatus(
      props.serviceCategory,
      serviceName.value
    );
    hasBotPat.value = result.hasBotPat === true;
  } catch {
    hasBotPat.value = false;
  }
}

function handleOpenChange(value: boolean) {
  if (!value && saveLoading.value) {
    return;
  }
  emit("update:open", value);
}

function handleCancel() {
  emit("update:open", false);
}

function goToStep(value: number) {
  if (saveLoading.value || value === step.value) {
    return;
  }
  if (value > step.value && !validateConnectionStep()) {
    return;
  }
  step.value = value;
}

function handleNext() {
  if (!validateConnectionStep()) {
    return;
  }
  step.value += 1;
}

function validateConnectionStep() {
  connectionErrors.value = validateConnectionData(
    props.serviceCategory,
    serviceType.value,
    connectionConfig.value
  );

  return Object.keys(connectionErrors.value).length === 0;
}

async function saveConnection() {
  if (!props.service.id || saveLoading.value || !canEditConnection.value) {
    return;
  }
  if (!validateConnectionStep()) {
    step.value = 1;
    return;
  }

  const nextConfig = buildConnectionConfig();
  // 三态：未动=不注入（后端隐式保留库存值）；输入新值=覆盖；触碰后清空=显式移除
  const clearing = botPatDirty.value && !botPatInput.value;
  let botPatOp: JsonPatchOperation | undefined;
  if (botPatDirty.value && botPatInput.value) {
    // 读面不回显 PAT 明文，键级补丁覆盖不到该键：按配置状态显式出 add/replace
    botPatOp = {
      op: hasBotPat.value ? "replace" : "add",
      path: "/connection/config/botPat",
      value: botPatInput.value,
    };
  }
  const nextConnection = {
    ...(props.service.connection ?? {}),
    config: nextConfig,
  };
  const patch = buildConnectionPatch(props.service.connection, nextConnection);
  if (botPatOp) {
    patch.push(botPatOp);
  }
  if (clearing) {
    patch.unshift({ op: "remove", path: "/connection/config/botPat" });
  }
  if (!patch.length) {
    emit("update:open", false);
    return;
  }

  saveLoading.value = true;
  try {
    const saved = await metadataClient.api.settingsServices.patchService(
      props.serviceCategory,
      props.service.id,
      patch
    );
    toast.success("连接配置已更新");
    emit("saved", saved);
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "保存连接配置失败");
  } finally {
    saveLoading.value = false;
  }
}

function buildConnectionConfig() {
  return buildEditableConnectionConfig(
    connectionConfig.value,
    filters.value,
    serviceType.value,
    filterPatternKeys.value
  );
}

function buildConnectionPatch(
  original: ServiceEntity["connection"],
  next: NonNullable<ServiceEntity["connection"]>
): ServicePatchPayload {
  if (!original) {
    return [{ op: "add", path: "/connection", value: next }];
  }

  // 键级补丁：读面对密钥字段（password 等）脱敏回显，整体 replace 会把掩码串
  // 写回库存真值（采集执行凭掩码连库必败）；未变更键不进补丁，后端隐式保留
  const originalConfig = original.config ?? {};
  const nextConfigField = next.config ?? {};
  const ops: ServicePatchPayload = [];
  const keys = new Set([
    ...Object.keys(originalConfig),
    ...Object.keys(nextConfigField),
  ]);
  for (const key of keys) {
    // botPat 不回显、由 PAT 三态逻辑单独出补丁
    if (key === "botPat") {
      continue;
    }
    const before = originalConfig[key];
    const after = nextConfigField[key];
    if (JSON.stringify(before) === JSON.stringify(after)) {
      continue;
    }
    if (after === undefined) {
      ops.push({ op: "remove", path: `/connection/config/${key}` });
      continue;
    }
    ops.push({
      op: before !== undefined ? "replace" : "add",
      path: `/connection/config/${key}`,
      value: after,
    });
  }
  return ops;
}

function setFilterValue(key: string, value: TagInputValue) {
  filters.value = {
    ...filters.value,
    [key]: normalizePatterns(value),
  };
}

function handleBotPatInput(value: string | number) {
  botPatInput.value = String(value);
  botPatDirty.value = true;
}

function readFilters(config: Record<string, unknown>) {
  const output: Record<string, string[]> = {};
  for (const field of getFilterFields(props.serviceCategory)) {
    output[field.includeKey] = normalizePatterns(getDottedValue(config, field.includeKey));
    output[field.excludeKey] = normalizePatterns(getDottedValue(config, field.excludeKey));
  }
  return output;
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

function getDottedValue(target: Record<string, unknown>, path: string) {
  let cursor: unknown = target;
  for (const part of path.split(".")) {
    if (!cursor || typeof cursor !== "object") {
      return undefined;
    }
    cursor = (cursor as Record<string, unknown>)[part];
  }
  return cursor;
}

function cloneRecord(value: Record<string, unknown>) {
  return JSON.parse(JSON.stringify(value)) as Record<string, unknown>;
}

void [
  Button,
  ConnectionSchemaForm,
  CustomTagInput,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  getServiceIconSrc,
  goToStep,
  handleBotPatInput,
  handleCancel,
  handleNext,
  handleOpenChange,
  hasBotPat,
  Input,
  lastStepValue,
  Label,
  Loader2Icon,
  PlugIcon,
  saveConnection,
  serviceName,
  serviceTitle,
  setFilterValue,
  TestConnectionDialog,
  testConnectionConfig,
  botPatInput,
];
</script>
