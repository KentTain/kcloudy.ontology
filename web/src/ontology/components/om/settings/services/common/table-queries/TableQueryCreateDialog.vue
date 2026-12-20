<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[92vh] max-w-3xl flex-col gap-0 p-0 sm:max-w-3xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ isEditMode ? "编辑查询" : "新增查询" }}</DialogTitle>
        <DialogDescription
          >{{ isEditMode ? "更新数据表相关 SQL 查询和关联信息。" : "保存数据表相关 SQL 查询，并关联查询语句被使用的位置。" }}</DialogDescription
        >
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="table-query-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <FormField name="query" v-slot="{ value, handleChange }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>SQL 查询</span>
                </FormLabel>
                <FormControl>
                  <CodeMirrorEditor
                    height="220px"
                    language="sql"
                    placeholder="请输入 SQL 查询"
                    :disabled="saveLoading"
                    :line-wrapping="true"
                    :model-value="String(value ?? '')"
                    :show-copy="false"
                    @update:model-value="handleChange" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="queryUsedIn" v-slot="{ value, handleChange }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span>查询语句被使用在</span>
                </FormLabel>
                <FormControl>
                  <UniversalSelect
                    clearable
                    empty-text="暂无数据表"
                    label-key="label"
                    multiple
                    placeholder="请选择数据表"
                    value-key="id"
                    :disabled="saveLoading"
                    :has-more="tableOptionsHasMore"
                    :loading="tableOptionsLoading"
                    :max-tag-count="2"
                    :model-value="queryUsedInValue(value)"
                    :options="tableOptions"
                    @load-more="loadMoreTableOptions"
                    @search="searchTableOptions"
                    @update:model-value="(options) => handleChange(normalizeQueryUsedInValue(options))">
                    <template #option="{ option }">
                      <div class="grid min-w-0 gap-1 py-1">
                        <span class="truncate text-sm font-medium text-foreground">{{ option.label }}</span>
                        <span class="truncate text-xs text-muted-foreground">{{ option.fullyQualifiedName || "-" }}</span>
                      </div>
                    </template>
                    <template #selected-option="{ option }">
                      <span class="max-w-[150px] truncate">{{ option.label }}</span>
                    </template>
                  </UniversalSelect>
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <div class="grid items-start gap-4 md:grid-cols-1">
              <FormField name="tags" v-slot="{}" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>标签</FormLabel>
                  <FormControl>
                    <TagPicker placeholder="选择标签" v-model="selectedTags" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="owners" v-slot="{}" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>所有者</FormLabel>
                  <FormControl>
                    <UserPicker multiple placeholder="选择所有者" v-model="selectedOwners" :disabled="saveLoading" :max-tag-count="2" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>描述</FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-18" placeholder="说明这个查询的用途、背景或使用场景" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="closeDialog()">取消</Button>
          <Button type="submit" :disabled="saveLoading || !canSubmit">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            {{ isEditMode ? "保存" : "创建" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, onBeforeUnmount, ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { CodeMirrorEditor, UniversalSelect } from "@/components";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Textarea } from "@/components/ui/textarea";
import {
  type EntityReference,
  type JsonPatchOperation,
  metadataClient,
  type QueryEntity,
  type TableDetailEntity,
  type TableEntity,
} from "@/ontology/api/om";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import {
  normalizeTagForSubmit,
  tagOptionsFromLabels,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";
import type { EntityReferenceOption } from "@/ontology/components/om/common/user-picker/entity-reference-option";
import {
  optionsFromReferences,
  referencesFromOptions,
  userToReferenceOption,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import {
  databaseDisplayName,
  isAbortError,
  searchTotal,
} from "../../database-service/database-table-details/database-table-detail-types";

interface TableQueryUsedInOption {
  fullyQualifiedName?: string;
  id: string;
  label: string;
  name?: string;
  type: "table";
}

interface QueryFormValues {
  description: string;
  query: string;
  queryUsedIn: TableQueryUsedInOption[];
}

interface QueryUsedInReference {
  displayName?: string;
  fullyQualifiedName?: string;
  id?: string;
  name?: string;
  type?: string;
}

const props = defineProps<{
  table: TableDetailEntity;
}>();

const emit = defineEmits<{
  saved: [query: QueryEntity];
}>();

const userStore = useMetadataUserStore();
const open = ref(false);
const saveLoading = ref(false);
const editingQuery = ref<QueryEntity>();
const selectedOwners = ref<EntityReferenceOption[]>([]);
const selectedTags = ref<TagLabelOption[]>([]);
const tableOptions = ref<TableQueryUsedInOption[]>([]);
const tableOptionsLoading = ref(false);
const tableOptionsHasMore = ref(false);
const tableSearchTerm = ref("");
const tableSearchOffset = ref(0);
let tableOptionsController: AbortController | undefined;
let tableSearchTimer: number | undefined;

const formSchema = toTypedSchema(
  z.object({
    description: z.string().max(4000, "描述不能超过4000个字符").optional(),
    owners: z.array(z.custom<EntityReferenceOption>()).optional(),
    query: z.string().trim().min(1, "请输入 SQL 查询"),
    queryUsedIn: z
      .array(
        z.object({
          fullyQualifiedName: z.string().optional(),
          id: z.string().min(1),
          label: z.string(),
          name: z.string().optional(),
          type: z.literal("table"),
        })
      )
      .optional(),
    tags: z.array(z.custom<TagLabelOption>()).optional(),
  })
);

const { handleSubmit, resetForm, values } = useForm<QueryFormValues>({
  initialValues: defaultFormValues(),
  validationSchema: formSchema,
});

const isEditMode = computed(() => Boolean(editingQuery.value?.id));
const canCreate = computed(() =>
  Boolean(props.table.id && tableServiceName.value && userStore.user?.id)
);
const canSubmit = computed(() =>
  isEditMode.value ? Boolean(editingQuery.value?.id) : canCreate.value
);
const tableServiceName = computed(
  () =>
    props.table.service?.fullyQualifiedName ||
    props.table.service?.name ||
    serviceNameFromTable(props.table.fullyQualifiedName || props.table.name)
);

const onSubmit = handleSubmit(async (formValues) => {
  if (saveLoading.value || !canSubmit.value) {
    if (!canSubmit.value) {
      toast.error("缺少当前用户、数据表或服务信息，无法创建查询");
    }
    return;
  }

  saveLoading.value = true;
  try {
    if (isEditMode.value && editingQuery.value?.id) {
      const saved = await updateQuery(editingQuery.value, formValues);
      toast.success("查询已更新");
      emit("saved", saved);
      closeDialog(true);
      return;
    }

    const saved = await metadataClient.api.query.create({
      description: normalizeOptionalString(formValues.description),
      owners: selectedOwnerReferences(),
      query: formValues.query.trim(),
      queryDate: Date.now(),
      queryUsedIn: queryUsedInReferences(formValues.queryUsedIn ?? []),
      service: tableServiceName.value,
      tags: selectedTags.value.map((option) => normalizeTagForSubmit(option.tag)),
    });
    toast.success("查询已创建");
    emit("saved", saved);
    closeDialog(true);
  } catch (error) {
    toast.error(
      error instanceof Error ? error.message : isEditMode.value ? "更新查询失败" : "创建查询失败"
    );
  } finally {
    saveLoading.value = false;
  }
});

onBeforeUnmount(() => {
  tableOptionsController?.abort();
  if (tableSearchTimer) {
    window.clearTimeout(tableSearchTimer);
  }
});

function openCreateDialog() {
  editingQuery.value = undefined;
  resetSelectedMetadata();
  resetForm({
    values: defaultFormValues(),
  });
  open.value = true;
  void loadTableOptions("", true);
}

function openEditDialog(query: QueryEntity) {
  editingQuery.value = query;
  selectedOwners.value = optionsFromReferences(query.owners);
  selectedTags.value = tagOptionsFromLabels(query.tags);
  resetForm({
    values: {
      description: stripHtmlString(query.description),
      query: query.query ?? "",
      queryUsedIn: queryUsedInOptions(query),
    },
  });
  open.value = true;
  void loadTableOptions("", true);
}

function closeDialog(force = false) {
  if (saveLoading.value && !force) {
    return;
  }
  open.value = false;
  resetDialog();
}

function handleOpenChange(nextOpen: boolean) {
  if (!nextOpen && saveLoading.value) {
    return;
  }

  open.value = nextOpen;
  if (!nextOpen) {
    resetDialog();
  }
}

function resetDialog() {
  editingQuery.value = undefined;
  tableOptionsController?.abort();
  if (tableSearchTimer) {
    window.clearTimeout(tableSearchTimer);
  }
  tableOptions.value = [];
  tableOptionsLoading.value = false;
  tableOptionsHasMore.value = false;
  tableSearchTerm.value = "";
  tableSearchOffset.value = 0;
  resetSelectedMetadata();
  resetForm({
    values: defaultFormValues(),
  });
}

function defaultFormValues(): QueryFormValues {
  return {
    description: "",
    query: "",
    queryUsedIn: [],
  };
}

function currentTableOption(): TableQueryUsedInOption | undefined {
  if (!props.table.id) {
    return undefined;
  }

  return {
    fullyQualifiedName: props.table.fullyQualifiedName,
    id: props.table.id,
    label: tableOptionLabel(props.table),
    name: props.table.name,
    type: "table",
  };
}

function queryUsedInValue(value: unknown) {
  return Array.isArray(value) ? (value as TableQueryUsedInOption[]) : [];
}

function normalizeQueryUsedInValue(
  options: TableQueryUsedInOption | TableQueryUsedInOption[] | null
) {
  return Array.isArray(options) ? options : options ? [options] : [];
}

function queryUsedInReferences(options: TableQueryUsedInOption[]) {
  const option = currentTableOption();
  return uniqueTableOptions([...(option ? [option] : []), ...options]).map<EntityReference>(
    tableOptionToReference
  );
}

function tableOptionToReference(option: TableQueryUsedInOption): EntityReference {
  return {
    displayName: option.label,
    fullyQualifiedName: option.fullyQualifiedName,
    id: option.id,
    name: option.name,
    type: "table",
  };
}

function selectedOwnerReferences() {
  return referencesFromOptions(selectedOwners.value) ?? defaultOwnerReferences();
}

function defaultOwnerReferences(): EntityReference[] {
  return userStore.user?.id
    ? [
        {
          id: userStore.user.id,
          type: "user",
        },
      ]
    : [];
}

function resetSelectedMetadata() {
  selectedOwners.value = userStore.user ? [userToReferenceOption(userStore.user)] : [];
  selectedTags.value = [];
}

function searchTableOptions(query: string) {
  if (tableSearchTimer) {
    window.clearTimeout(tableSearchTimer);
  }
  tableSearchTimer = window.setTimeout(() => {
    void loadTableOptions(query, true);
  }, 300);
}

function loadMoreTableOptions() {
  if (tableOptionsLoading.value || !tableOptionsHasMore.value) {
    return;
  }
  void loadTableOptions(tableSearchTerm.value, false);
}

async function loadTableOptions(query: string, reset: boolean) {
  tableOptionsController?.abort();
  const controller = new AbortController();
  tableOptionsController = controller;
  tableOptionsLoading.value = true;

  if (reset) {
    tableSearchTerm.value = query;
    tableSearchOffset.value = 0;
    tableOptionsHasMore.value = false;
  }

  const limit = 25;
  const from = reset ? 0 : tableSearchOffset.value;
  try {
    const response = await metadataClient.api.database.searchTables({
      deleted: false,
      from,
      limit,
      query: query.trim(),
      signal: controller.signal,
    });
    const fetchedOptions = response.hits.hits
      .map((hit) => tableToOption(hit._source))
      .filter((option): option is TableQueryUsedInOption => Boolean(option));
    const nextOptions = reset
      ? mergeSelectedOptions(fetchedOptions)
      : uniqueTableOptions([...tableOptions.value, ...fetchedOptions]);
    const total = searchTotal(response.hits.total);

    if (tableOptionsController !== controller) {
      return;
    }
    tableOptions.value = nextOptions;
    tableSearchOffset.value = from + limit;
    tableOptionsHasMore.value = tableSearchOffset.value < total;
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "数据表选项加载失败");
    }
  } finally {
    if (tableOptionsController === controller) {
      tableOptionsLoading.value = false;
    }
  }
}

function mergeSelectedOptions(options: TableQueryUsedInOption[]) {
  return uniqueTableOptions([...queryUsedInValue(values.queryUsedIn), ...options]).filter(
    (option) => option.id !== props.table.id
  );
}

function tableToOption(table?: TableEntity): TableQueryUsedInOption | undefined {
  if (!table?.id || table.id === props.table.id) {
    return undefined;
  }

  return {
    fullyQualifiedName: table.fullyQualifiedName,
    id: table.id,
    label: tableOptionLabel(table),
    name: table.name,
    type: "table",
  };
}

function tableOptionLabel(
  table: Partial<Pick<TableEntity, "displayName" | "fullyQualifiedName" | "name">>
) {
  return databaseDisplayName(table);
}

function uniqueTableOptions(options: TableQueryUsedInOption[]) {
  const map = new Map<string, TableQueryUsedInOption>();
  for (const option of options) {
    if (option.id) {
      map.set(option.id, option);
    }
  }
  return [...map.values()];
}

function normalizeOptionalString(value?: string) {
  const normalized = value?.trim();
  return normalized ? normalized : undefined;
}

async function updateQuery(query: QueryEntity, formValues: QueryFormValues) {
  const patch = buildEditPatch(query, formValues);
  if (!patch.length) {
    return query;
  }
  return metadataClient.api.query.patch(query.id ?? "", patch);
}

function buildEditPatch(query: QueryEntity, formValues: QueryFormValues): JsonPatchOperation[] {
  const patches: JsonPatchOperation[] = [];
  pushScalarPatch(patches, "/query", query.query, formValues.query.trim());
  pushScalarPatch(
    patches,
    "/description",
    normalizeOptionalString(query.description),
    normalizeOptionalString(formValues.description)
  );

  const nextUsedIn = queryUsedInReferences(formValues.queryUsedIn ?? []);
  if (!sameReferences(queryUsedInReferences(queryUsedInOptions(query)), nextUsedIn)) {
    patches.push({
      op: query.queryUsedIn === undefined ? "add" : "replace",
      path: "/queryUsedIn",
      value: nextUsedIn,
    });
  }

  const nextOwners = referencesFromOptions(selectedOwners.value) ?? [];
  if (!sameReferences(query.owners ?? [], nextOwners)) {
    patches.push({
      op: query.owners === undefined ? "add" : "replace",
      path: "/owners",
      value: nextOwners,
    });
  }

  const nextTags = selectedTags.value.map((option) => normalizeTagForSubmit(option.tag));
  if (!sameTags(query.tags ?? [], nextTags)) {
    patches.push({
      op: query.tags === undefined ? "add" : "replace",
      path: "/tags",
      value: nextTags,
    });
  }

  return patches;
}

function pushScalarPatch(
  patches: JsonPatchOperation[],
  path: string,
  current?: string,
  next?: string
) {
  if ((current ?? "") === (next ?? "")) {
    return;
  }
  if (next) {
    patches.push({
      op: current === undefined ? "add" : "replace",
      path,
      value: next,
    });
    return;
  }
  if (current !== undefined) {
    patches.push({
      op: "remove",
      path,
    });
  }
}

function queryUsedInOptions(query: QueryEntity) {
  return queryUsedInReferencesRaw(query)
    .map((reference) => ({
      fullyQualifiedName: reference.fullyQualifiedName,
      id: reference.id ?? "",
      label: tableOptionLabel(reference),
      name: reference.name,
      type: "table" as const,
    }))
    .filter((option) => option.id && option.id !== props.table.id);
}

function queryUsedInReferencesRaw(query: QueryEntity): QueryUsedInReference[] {
  return Array.isArray(query.queryUsedIn) ? (query.queryUsedIn as QueryUsedInReference[]) : [];
}

function sameReferences(left: EntityReference[], right: EntityReference[]) {
  const normalize = (values: EntityReference[]) =>
    values
      .map((item) => item.id || item.fullyQualifiedName || item.name || "")
      .filter(Boolean)
      .sort()
      .join("|");
  return normalize(left) === normalize(right);
}

function sameTags(left: QueryEntity["tags"], right: QueryEntity["tags"]) {
  const normalize = (values: QueryEntity["tags"]) =>
    (values ?? [])
      .map((item) => item.tagFQN || item.name || "")
      .filter(Boolean)
      .sort()
      .join("|");
  return normalize(left) === normalize(right);
}

function stripHtmlString(value?: string) {
  return value ? value.replace(/<[^>]*>/g, "") : "";
}

function serviceNameFromTable(fqn?: string) {
  return splitFqn(fqn || "").at(0) || "";
}

function splitFqn(fqn: string) {
  const parts: string[] = [];
  let current = "";
  let quote: string | undefined;

  for (const char of fqn) {
    if ((char === '"' || char === "`") && !quote) {
      quote = char;
      continue;
    }
    if (quote && char === quote) {
      quote = undefined;
      continue;
    }
    if (char === "." && !quote) {
      parts.push(current);
      current = "";
      continue;
    }
    current += char;
  }

  if (current) {
    parts.push(current);
  }

  return parts;
}

defineExpose({
  openCreateDialog,
  openEditDialog,
});
</script>
