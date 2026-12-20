<template>
  <section class="grid gap-4">
    <div class="flex shrink-0 flex-col gap-3 md:flex-row md:items-center md:justify-between px-1">
      <div>
        <h2 class="text-sm font-semibold">连接配置</h2>
        <p class="mt-1 text-xs text-muted-foreground">按连接器 JSON schema 顺序只读展示，密钥字段已脱敏。</p>
      </div>
      <div class="flex items-center gap-2">
        <Button type="button" :disabled="!canEditConnection" @click="editConnection">
          <SquarePenIcon class="size-4" />
          编辑连接
        </Button>
      </div>
    </div>

    <TestConnectionDialog
      :connection-config="connectionConfig"
      :disabled="!canTest"
      :service-category="serviceCategory"
      :service-name="service.name"
      :service-type="service.serviceType || ''" />

    <ServiceConnectionDetails :config="connectionConfig" :service-category="serviceCategory" :service-type="service.serviceType || ''" />

    <div class="overflow-hidden rounded-lg border bg-background">
      <div class="flex items-center justify-between border-b bg-muted/80 px-4 py-3">
        <div class="flex items-center gap-1.5">
          <h3 class="text-sm font-medium">执行凭证 PAT</h3>
          <SmartTooltip content="采集代理与质量测试访问平台 API 所需的服务账号凭证；明文不出站，此处仅展示配置状态。">
            <CircleHelpIcon class="size-3.5 shrink-0 text-muted-foreground/80" />
          </SmartTooltip>
        </div>
        <Loader2Icon class="size-4 animate-spin text-muted-foreground" v-if="credentialChecking" />
        <Badge v-else :variant="hasBotPat ? 'default' : 'secondary'">{{ hasBotPat ? "已配置" : "未配置" }}</Badge>
      </div>
      <div class="px-4 py-3">
        <p class="text-xs leading-5 text-muted-foreground">
          本服务下采集代理与质量测试访问平台 API 所需的服务账号凭证，在
          <RouterLink class="text-primary underline-offset-2 hover:underline" to="/iam/bots">系统管理 · 服务账号</RouterLink>
          签发（明文仅签发时返回一次，出站恒脱敏）。此处仅展示配置状态，配置或更换请通过「编辑连接」。
        </p>
      </div>
    </div>

    <EditConnectionDialog
      v-model:open="editOpen"
      :permissions="permissions"
      :service="service"
      :service-category="serviceCategory"
      @saved="(value) => handleSaved(value)" />
  </section>
</template>

<script lang="ts" setup>
import { CircleHelpIcon, Loader2Icon, SquarePenIcon } from "lucide-vue-next";
import { computed, onMounted, ref } from "vue";
import { Badge, SmartTooltip } from "@/components";
import { Button } from "@/components/ui/button";
import { metadataClient, type ServiceCategory, type ServiceEntity } from "@/ontology/api/om";
import TestConnectionDialog from "../../TestConnectionDialog.vue";
import type { ServiceDetailPermissions } from "../service-permissions";
import { canTestConnection } from "../service-permissions";
import EditConnectionDialog from "./EditConnectionDialog.vue";
import ServiceConnectionDetails from "./ServiceConnectionDetails.vue";

const props = withDefaults(
  defineProps<{
    permissions: ServiceDetailPermissions;
    service: ServiceEntity;
    serviceCategory?: ServiceCategory;
  }>(),
  {
    serviceCategory: "databaseServices",
  }
);

const emit = defineEmits<{
  saved: [service: ServiceEntity];
}>();

const editOpen = ref(false);
const connectionConfig = computed(() => props.service.connection?.config ?? {});
const canEditConnection = computed(() => props.permissions.edit && !props.service.deleted);
const canTest = computed(() =>
  canTestConnection(props.permissions, props.service, props.serviceCategory)
);
/** 执行凭证 PAT 配置状态（读面明文已剥除，仅返回是否已配置） */
const credentialChecking = ref(true);
const hasBotPat = ref(false);

async function loadCredentialStatus() {
  credentialChecking.value = true;
  try {
    const result = await metadataClient.api.settingsServices.getServiceCredentialStatus(
      props.serviceCategory,
      props.service.fullyQualifiedName || props.service.name
    );
    hasBotPat.value = result.hasBotPat === true;
  } catch {
    hasBotPat.value = false;
  } finally {
    credentialChecking.value = false;
  }
}

function handleSaved(value: ServiceEntity) {
  emit("saved", value);
  void loadCredentialStatus();
}

onMounted(loadCredentialStatus);

function editConnection() {
  if (!canEditConnection.value) {
    return;
  }
  editOpen.value = true;
}

void [
  Badge,
  Button,
  CircleHelpIcon,
  Loader2Icon,
  SmartTooltip,
  canEditConnection,
  canTest,
  connectionConfig,
  credentialChecking,
  EditConnectionDialog,
  emit,
  editConnection,
  handleSaved,
  hasBotPat,
  loadCredentialStatus,
  ServiceConnectionDetails,
  SquarePenIcon,
  TestConnectionDialog,
];
</script>
