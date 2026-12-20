<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4 md:p-5">
      <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div class="min-w-0 space-y-1">
          <h1 class="truncate text-xl font-semibold tracking-normal">{{ entityOption?.label ?? "未知实体" }}</h1>
          <p class="max-w-3xl text-sm text-muted-foreground">
            {{ entityOption?.description ?? "未识别的自定义属性实体类型。" }}
          </p>
        </div>
        <div class="flex shrink-0 flex-wrap items-center gap-2">
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger as-child>
                <Button type="button" :disabled="!canEdit || loading || !typeDetail?.id" @click="openCreate">
                  <PlusIcon class="size-4" />
                  添加属性
                </Button>
              </TooltipTrigger>
              <TooltipContent v-if="!canEdit">没有执行该操作的权限</TooltipContent>
            </Tooltip>
          </TooltipProvider>
        </div>
      </header>

      <section class="flex min-h-0 flex-1 items-center justify-center rounded-md border bg-background p-8 text-center" v-if="!entityOption">
        <div>
          <CircleAlertIcon class="mx-auto size-9 text-muted-foreground" />
          <h2 class="mt-3 text-sm font-semibold">未识别的自定义属性页面</h2>
          <p class="mt-2 text-sm text-muted-foreground">当前 tab-key 为 {{ tabKey }}，不会请求默认实体类型。</p>
        </div>
      </section>

      <section class="flex min-h-0 flex-1 items-center justify-center rounded-md border bg-background p-8 text-center" v-else-if="error">
        <div>
          <CircleAlertIcon class="mx-auto size-9 text-destructive" />
          <h2 class="mt-3 text-sm font-semibold">自定义属性加载失败</h2>
          <p class="mt-2 max-w-lg text-sm text-muted-foreground">{{ error }}</p>
          <Button class="mt-4" type="button" variant="outline" @click="fetchTypeDetail">
            <RefreshCwIcon class="size-4" />
            重试
          </Button>
        </div>
      </section>

      <section class="flex min-h-0 flex-1 flex-col overflow-hidden bg-background" v-else>
        <Tabs class="flex min-h-0 flex-1 flex-col gap-0 overflow-hidden" v-model="activeTab">
          <div class="shrink-0 pb-3">
            <TabsList class="grid w-fit grid-cols-2 items-center">
              <TabsTrigger class="gap-1 font-normal items-center px-0" value="custom-properties">
                自定义属性
                <Badge class="rounded-sm px-1.5 h-5" variant="default" v-if="customProperties.length > 0">{{ customProperties.length }}</Badge>
              </TabsTrigger>
              <TabsTrigger class="font-normal gap-1" value="schema">数据模式(Schema)</TabsTrigger>
            </TabsList>
          </div>

          <TabsContent class="m-0 min-h-0 flex-1 overflow-hidden px-1" value="custom-properties">
            <div class="grid gap-2 rounded-md border p-3" v-if="loading">
              <Skeleton class="h-10 w-full" v-for="index in 6" :key="index" />
            </div>
            <div class="flex h-full min-h-0 flex-col overflow-hidden" v-else>
              <div class="mb-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800" v-if="permissionError">
                权限获取失败，当前页面已按只读模式展示。
              </div>
              <CustomPropertyTable :can-edit="canEdit" :custom-properties="customProperties" @delete="openDeleteConfirm" @edit="openEdit" />
            </div>
          </TabsContent>

          <TabsContent class="m-0 min-h-0 flex-1 overflow-hidden px-1" value="schema">
            <div class="grid gap-2 rounded-md border p-3" v-if="loading">
              <Skeleton class="h-[480px] w-full" />
            </div>
            <div class="flex h-full min-h-0 flex-col gap-3 overflow-hidden" v-else>
              <div class="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800" v-if="schemaState.parseError">
                数据模式解析失败，以下为后端返回的原始内容。
              </div>
              <CodeMirrorEditor
                class="min-h-0 flex-1"
                height="100%"
                language="json"
                mode="readonly"
                readonly
                :line-wrapping="true"
                :min-height="'480px'"
                :model-value="schemaState.content" />
            </div>
          </TabsContent>
        </Tabs>
      </section>

      <CustomPropertyDialog
        v-if="typeDetail"
        v-model:open="dialogOpen"
        :custom-property="activeProperty"
        :mode="dialogMode"
        :saving="saving"
        :type-detail="typeDetail"
        @submit="saveProperty" />
    </div>
  </main>
</template>

<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/correctness/noUnusedVariables: Vue SFC template bindings are consumed by the Vue compiler.
import { CircleAlertIcon, PlusIcon, RefreshCwIcon } from "lucide-vue-next";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { CodeMirrorEditor } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import {
  type CustomProperty,
  type CustomPropertyPayload,
  type MetadataType,
  metadataClient,
} from "@/ontology/api/om";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import CustomPropertyDialog from "./CustomPropertyDialog.vue";
import CustomPropertyTable from "./CustomPropertyTable.vue";
import {
  type CustomPropertyEntityOption,
  getCustomPropertyEntityOption,
} from "./custom-property-options";
import {
  buildReplaceCustomPropertiesPatch,
  formatSchema,
  removeCustomProperty,
  replaceCustomProperty,
} from "./custom-property-utils";

type CustomPropertyTab = "custom-properties" | "schema";
type DialogMode = "add" | "edit";

const props = defineProps<{
  tabKey: string;
}>();

const messageBox = useMessageBox();
const userStore = useMetadataUserStore();

const activeTab = ref<CustomPropertyTab>("custom-properties");
const activeProperty = ref<CustomProperty>();
const dialogMode = ref<DialogMode>("add");
const dialogOpen = ref(false);
const error = ref("");
const loading = ref(false);
const permissionError = ref(false);
const saving = ref(false);
const typeDetail = ref<MetadataType>();
const canEditByPermission = ref(false);
let controller: AbortController | undefined;

const entityOption = computed<CustomPropertyEntityOption | undefined>(() =>
  getCustomPropertyEntityOption(props.tabKey)
);
const customProperties = computed(() => typeDetail.value?.customProperties ?? []);
const canEdit = computed(
  () => Boolean(userStore.user?.isAdmin) || (!permissionError.value && canEditByPermission.value)
);
const schemaState = computed(() => formatSchema(typeDetail.value?.schema));

useAppBreadcrumbs(() => [
  { label: "自定义属性" },
  { label: entityOption.value?.label ?? props.tabKey },
]);

watch(
  () => props.tabKey,
  () => {
    activeTab.value = "custom-properties";
    activeProperty.value = undefined;
    dialogOpen.value = false;
    void fetchTypeDetail();
  },
  { immediate: true }
);

onBeforeUnmount(() => {
  controller?.abort();
});

async function fetchTypeDetail() {
  controller?.abort();
  error.value = "";
  permissionError.value = false;
  canEditByPermission.value = false;
  typeDetail.value = undefined;

  if (!entityOption.value) {
    return;
  }

  controller = new AbortController();
  loading.value = true;
  try {
    const detail = await metadataClient.api.settingsCustomProperties.getTypeByFqn(
      entityOption.value.entityType,
      { signal: controller.signal }
    );
    typeDetail.value = {
      ...detail,
      customProperties: detail.customProperties ?? [],
    };
    await fetchEditPermission(detail);
  } catch (fetchError) {
    if (isAbortError(fetchError)) {
      return;
    }
    error.value = fetchError instanceof Error ? fetchError.message : "Type 详情加载失败";
  } finally {
    loading.value = false;
  }
}

async function fetchEditPermission(detail: MetadataType) {
  if (userStore.user?.isAdmin) {
    canEditByPermission.value = true;
    return;
  }

  if (!userStore.user) {
    try {
      await userStore.fetchCurrentUser();
    } catch {
      permissionError.value = true;
      return;
    }
  }

  if (userStore.user?.isAdmin) {
    canEditByPermission.value = true;
    return;
  }

  if (!detail.id || !userStore.user?.name) {
    permissionError.value = true;
    return;
  }

  try {
    const result = await metadataClient.api.access.evaluatePermission({
      operation: "EditAll",
      resource: "type",
      resourceId: detail.id,
      user: userStore.user.name,
    });
    canEditByPermission.value = Boolean(result.allowed);
  } catch (permissionFetchError) {
    if (!isAbortError(permissionFetchError)) {
      permissionError.value = true;
      toast.error(
        permissionFetchError instanceof Error ? permissionFetchError.message : "权限获取失败"
      );
    }
  }
}

function openCreate() {
  if (!canEdit.value) {
    toast.error("没有执行该操作的权限");
    return;
  }
  dialogMode.value = "add";
  activeProperty.value = undefined;
  dialogOpen.value = true;
}

function openEdit(property: CustomProperty) {
  if (!canEdit.value) {
    toast.error("没有执行该操作的权限");
    return;
  }
  dialogMode.value = "edit";
  activeProperty.value = property;
  dialogOpen.value = true;
}

async function saveProperty(property: CustomProperty | CustomPropertyPayload) {
  if (!typeDetail.value?.id) {
    toast.error("当前实体类型缺少 id，无法保存");
    return;
  }

  saving.value = true;
  try {
    if (dialogMode.value === "add") {
      await metadataClient.api.settingsCustomProperties.addPropertyToEntity(
        typeDetail.value.id,
        property as CustomPropertyPayload
      );
      toast.success("自定义属性创建成功");
    } else if (activeProperty.value) {
      const nextProperties = replaceCustomProperty(
        typeDetail.value,
        activeProperty.value.name,
        property as CustomProperty
      );
      const updated = await updateCustomProperties(nextProperties);
      typeDetail.value = {
        ...typeDetail.value,
        customProperties: updated.customProperties ?? nextProperties,
      };
      toast.success("自定义属性更新成功");
    }

    dialogOpen.value = false;
    activeProperty.value = undefined;
    if (dialogMode.value === "add") {
      await fetchTypeDetail();
    }
  } catch (saveError) {
    toast.error(saveError instanceof Error ? saveError.message : "保存失败");
  } finally {
    saving.value = false;
  }
}

function openDeleteConfirm(property: CustomProperty) {
  if (!canEdit.value) {
    toast.error("没有执行该操作的权限");
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }

      void deleteProperty(property).finally(done);
    },
    confirmText: "删除",
    content: `确定要删除属性「${property.displayName || property.name}」吗？此操作会从当前实体类型的自定义属性定义中移除该属性。`,
    title: `删除属性 ${property.name}`,
    type: "warning",
  });
}

async function deleteProperty(property: CustomProperty) {
  if (!typeDetail.value?.id) {
    toast.error("当前实体类型缺少 id，无法删除");
    return;
  }

  saving.value = true;
  try {
    const nextProperties = removeCustomProperty(typeDetail.value, property.name);
    const updated = await updateCustomProperties(nextProperties);
    typeDetail.value = {
      ...typeDetail.value,
      customProperties: updated.customProperties ?? nextProperties,
    };
    toast.success("自定义属性删除成功");
  } catch (deleteError) {
    toast.error(deleteError instanceof Error ? deleteError.message : "删除失败");
  } finally {
    saving.value = false;
  }
}

function updateCustomProperties(nextProperties: CustomProperty[]) {
  if (!typeDetail.value?.id) {
    throw new Error("当前实体类型缺少 id");
  }

  return metadataClient.api.settingsCustomProperties.updateType(
    typeDetail.value.id,
    buildReplaceCustomPropertiesPatch(nextProperties)
  );
}

function isAbortError(fetchError: unknown) {
  return fetchError instanceof DOMException && fetchError.name === "AbortError";
}
</script>
