<script lang="ts" setup>
import {
  CircleAlertIcon,
  Loader2Icon,
  RefreshCwIcon,
  SaveIcon,
  Settings2Icon,
  SquarePenIcon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import {
  type CustomProperty,
  type DatabaseEntity,
  type DatabaseSchemaEntity,
  type DataProduct,
  type Domain,
  type GlossaryTerm,
  type JsonPatchOperation,
  type Metric,
  metadataClient,
  type TableDetailEntity,
} from "@/ontology/api/om";
import {
  customPropertyDisplayName,
  propertyTypeDisplayName,
} from "@/ontology/components/om/settings/custom-properties/custom-property-utils";
import { databaseDisplayName } from "../../database-service/database-details/database-detail-types";

type CustomPropertyEntity =
  | DatabaseEntity
  | DatabaseSchemaEntity
  | DataProduct
  | Domain
  | GlossaryTerm
  | Metric
  | TableDetailEntity;

const props = defineProps<{
  entity: CustomPropertyEntity;
  entityType: "database" | string;
  hasEditAccess: boolean;
  hasPermission: boolean;
}>();

const emit = defineEmits<{
  updated: [extension: Record<string, unknown> | undefined];
}>();

const loading = ref(false);
const saving = ref(false);
const error = ref("");
const properties = ref<CustomProperty[]>([]);
const editOpen = ref(false);
const extensionDraft = ref("{}");

const extensionEntries = computed(() =>
  Object.entries(props.entity.extension ?? {}).filter(([, value]) => value !== undefined)
);

watch(
  () => [props.entityType, props.hasPermission],
  () => {
    void loadDefinitions();
  },
  { immediate: true }
);

async function loadDefinitions() {
  if (!props.hasPermission) {
    properties.value = [];
    error.value = "";
    return;
  }
  loading.value = true;
  error.value = "";
  try {
    properties.value =
      await metadataClient.api.settingsCustomProperties.getCustomPropertiesByEntityType(
        props.entityType
      );
  } catch (err) {
    properties.value = [];
    error.value = err instanceof Error ? err.message : "自定义属性定义接口暂未接入";
  } finally {
    loading.value = false;
  }
}

function openEditor() {
  extensionDraft.value = JSON.stringify(props.entity.extension ?? {}, null, 2);
  editOpen.value = true;
}

async function saveExtension() {
  if (!props.entity.id || !props.hasEditAccess) {
    return;
  }
  let nextExtension: Record<string, unknown>;
  try {
    const parsed = JSON.parse(extensionDraft.value || "{}");
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("extension 必须是 JSON 对象");
    }
    nextExtension = parsed as Record<string, unknown>;
  } catch (err) {
    toast.error(err instanceof Error ? err.message : "JSON 格式不合法");
    return;
  }

  saving.value = true;
  try {
    const updated =
      props.entityType === "glossaryTerm"
        ? await metadataClient.api.glossary.patchGlossaryTerm(
            props.entity.id,
            buildExtensionPatch(props.entity, nextExtension)
          )
        : props.entityType === "dataProduct"
          ? await metadataClient.api.dataProduct.patchDataProduct(
              props.entity.id,
              buildExtensionPatch(props.entity, nextExtension)
            )
          : props.entityType === "domain"
            ? await metadataClient.api.domain.patchDomain(
                props.entity.id,
                buildExtensionPatch(props.entity, nextExtension)
              )
            : props.entityType === "table"
              ? await metadataClient.api.table.patchById(
                  props.entity.id,
                  buildExtensionPatch(props.entity, nextExtension)
                )
              : props.entityType === "metric"
                ? await metadataClient.api.metrics.patchMetric(
                    props.entity.id,
                    buildExtensionPatch(props.entity, nextExtension)
                  )
                : props.entityType === "databaseSchema"
                  ? await metadataClient.api.database.patchDatabaseSchema(
                      props.entity.id,
                      buildExtensionPatch(props.entity, nextExtension)
                    )
                  : await metadataClient.api.database.patchDatabase(
                      props.entity.id,
                      buildExtensionPatch(props.entity, nextExtension)
                    );
    emit("updated", updated.extension ?? nextExtension);
    editOpen.value = false;
    toast.success("自定义属性已保存");
  } catch (err) {
    toast.error(err instanceof Error ? err.message : "自定义属性保存失败");
  } finally {
    saving.value = false;
  }
}

function extensionValue(name: string) {
  return props.entity.extension?.[name];
}

function buildExtensionPatch(
  source: CustomPropertyEntity,
  value: Record<string, unknown>
): JsonPatchOperation[] {
  return [
    {
      op: source.extension === undefined ? "add" : "replace",
      path: "/extension",
      value,
    },
  ];
}

function formatValue(value: unknown) {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  if (typeof value === "object") {
    return JSON.stringify(value, null, 2);
  }
  return String(value);
}

void [extensionValue, formatValue];
</script>

<template>
  <section class="pb-4">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-3">
      <div class="min-w-0 px-1">
        <h3 class="text-sm font-semibold">自定义属性</h3>
        <p class="truncate text-sm text-muted-foreground">{{ databaseDisplayName(entity) }} 的 extension 字段</p>
      </div>
      <Button size="sm" type="button" variant="outline" v-if="false" :disabled="!hasEditAccess || loading" @click="openEditor">
        <SquarePenIcon class="size-4" />
        编辑
      </Button>
    </div>

    <div class="flex min-h-60 items-center justify-center rounded-md border border-dashed p-8 text-center" v-if="!hasPermission">
      <div class="grid max-w-md justify-items-center gap-3">
        <Settings2Icon class="size-8 text-muted-foreground" />
        <div class="grid gap-1">
          <h3 class="text-sm font-semibold">无自定义属性查看权限</h3>
          <p class="text-sm text-muted-foreground">当前用户没有查看 {{ entityType }} 自定义字段的权限。</p>
        </div>
      </div>
    </div>

    <div class="flex min-h-60 items-center justify-center" v-else-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="grid gap-3" v-else>
      <div class="flex flex-wrap items-center gap-3 rounded-md border border-destructive/35 bg-destructive/5 p-4" role="alert" v-if="error">
        <CircleAlertIcon class="size-5 shrink-0 text-destructive" />
        <div class="min-w-0 flex-1">
          <p class="text-sm font-medium">自定义属性定义加载失败</p>
          <p class="break-words text-sm text-muted-foreground">{{ error }}</p>
        </div>
        <Button size="sm" type="button" variant="outline" @click="loadDefinitions">
          <RefreshCwIcon class="size-4" />
          重试
        </Button>
      </div>

      <div class="rounded-md border bg-background" v-if="properties.length">
        <div class="grid gap-2 border-b p-4 last:border-b-0 md:grid-cols-[220px_minmax(0,1fr)]" v-for="property in properties" :key="property.name">
          <div class="min-w-0">
            <p class="truncate text-sm font-medium" :title="customPropertyDisplayName(property)">{{ customPropertyDisplayName(property) }}</p>
            <p class="truncate text-xs text-muted-foreground" :title="propertyTypeDisplayName(property.propertyType.name)">
              {{ propertyTypeDisplayName(property.propertyType.name) }}
            </p>
          </div>
          <pre class="m-0 whitespace-pre-wrap text-sm text-muted-foreground">{{ formatValue(extensionValue(property.name)) }}</pre>
        </div>
      </div>

      <div class="rounded-md border bg-background" v-else-if="extensionEntries.length">
        <div class="grid gap-2 border-b p-4 last:border-b-0 md:grid-cols-[220px_minmax(0,1fr)]" v-for="[ key, value ] in extensionEntries" :key="key">
          <div class="min-w-0 text-sm font-medium">{{ key }}</div>
          <pre class="m-0 whitespace-pre-wrap text-sm text-muted-foreground">{{ formatValue(value) }}</pre>
        </div>
      </div>

      <div class="flex min-h-60 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else>
        <div class="grid max-w-md justify-items-center gap-3">
          <div class="flex size-11 items-center justify-center rounded-md bg-muted text-muted-foreground">
            <Settings2Icon class="size-5" />
          </div>
          <div class="grid gap-1">
            <h3 class="text-sm font-semibold">暂无自定义属性</h3>
            <p class="text-sm text-muted-foreground">当前没有为 {{ entityType }} 数据资产定义自定义属性</p>
          </div>
        </div>
      </div>
    </div>

    <Dialog v-model:open="editOpen">
      <DialogContent class="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>编辑自定义属性</DialogTitle>
          <DialogDescription>保存内容会通过 {{ entityType }} PATCH 更新 extension 字段。</DialogDescription>
        </DialogHeader>
        <Textarea class="min-h-80 font-mono text-xs" spellcheck="false" v-model="extensionDraft" />
        <DialogFooter>
          <Button type="button" variant="outline" :disabled="saving" @click="editOpen = false">取消</Button>
          <Button type="button" :disabled="saving" @click="saveExtension">
            <Loader2Icon class="size-4 animate-spin" v-if="saving" />
            <SaveIcon class="size-4" v-else />
            保存
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </section>
</template>
