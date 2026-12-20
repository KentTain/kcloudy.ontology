<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-4xl flex-col gap-0 p-0 sm:max-w-4xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ isEdit ? "编辑关系类型" : "添加关系类型" }}</DialogTitle>
        <DialogDescription>
          {{ isEdit ? "更新术语关系类型的展示、基数和图谱配置。" : "创建可用于词汇表术语之间的自定义语义关系类型。" }}
        </DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="glossary-term-relation-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid items-start gap-4 md:grid-cols-2">
              <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>名称</span>
                  </FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 broader" :disabled="isEdit || saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>显示名称</span>
                  </FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 Broader" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="category" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>分类</span>
                  </FormLabel>
                  <FormControl>
                    <Select
                      placeholder="请选择分类"
                      trigger-class="w-full"
                      :disabled="saveLoading"
                      :model-value="value"
                      :options="categoryOptions"
                      :searchable="false"
                      @update:model-value="(nextValue) => handleChange(nextValue)" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="cardinality" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>基数</span>
                  </FormLabel>
                  <FormControl>
                    <Select
                      placeholder="请选择基数"
                      trigger-class="w-full"
                      :disabled="saveLoading"
                      :model-value="value"
                      :options="cardinalityOptions"
                      :searchable="false"
                      @update:model-value="(nextValue) => handleChange(nextValue)" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
              <FormField name="inverseRelation" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel class="inline-flex items-center gap-1">
                    <span>逆向关系</span>
                    <SmartTooltip
                      class="inline-flex size-4 cursor-help items-center justify-center rounded-full text-muted-foreground"
                      content="指定表示该关系反向含义的关系类型，例如 narrower 是 broader 的逆向关系。">
                      <CircleHelpIcon class="size-3.5" />
                    </SmartTooltip>
                  </FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 narrower" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="rdfPredicate" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel class="inline-flex items-center gap-1">
                    <span>RDF 谓词</span>
                    <SmartTooltip
                      class="inline-flex size-4 cursor-help items-center justify-center rounded-full text-muted-foreground"
                      content="该关系类型对应的 RDF 谓词 URI，例如 skos:broader、skos:exactMatch。">
                      <CircleHelpIcon class="size-3.5" />
                    </SmartTooltip>
                  </FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" :placeholder="urlPlaceholder" :disabled="saveLoading" />
                  </FormControl>
                  <p class="pl-1 text-xs text-destructive" v-if="rdfPredicateDuplicateNames.length">已被 {{ rdfPredicateDuplicateNames.join("、") }} 使用</p>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <div class="grid items-start gap-4 rounded-md border border-dashed p-4 md:grid-cols-2" v-if="values.cardinality === RelationCardinality.Custom">
              <FormField name="sourceMax" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>Source Max</FormLabel>
                  <FormControl>
                    <Input
                      min="1"
                      placeholder="无限制"
                      type="number"
                      :disabled="saveLoading"
                      :model-value="numberInputValue(value)"
                      @update:model-value="(nextValue) => handleChange(parseOptionalInteger(nextValue))" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="targetMax" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>Target Max</FormLabel>
                  <FormControl>
                    <Input
                      min="1"
                      placeholder="无限制"
                      type="number"
                      :disabled="saveLoading"
                      :model-value="numberInputValue(value)"
                      @update:model-value="(nextValue) => handleChange(parseOptionalInteger(nextValue))" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <div class="grid items-start gap-4 md:grid-cols-2">
              <FormField name="color" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel class="inline-flex items-center gap-1">
                    <span>颜色</span>
                    <SmartTooltip
                      class="inline-flex size-4 cursor-help items-center justify-center rounded-full text-muted-foreground"
                      content="在本体图谱中可视化该关系类型时使用的 HEX 颜色，例如 #1890ff。">
                      <CircleHelpIcon class="size-3.5" />
                    </SmartTooltip>
                  </FormLabel>
                  <FormControl>
                    <Select
                      placeholder="请选择颜色"
                      trigger-class="w-full"
                      :disabled="saveLoading"
                      :model-value="value"
                      :options="colorSelectOptions"
                      @update:model-value="(nextValue) => handleChange(nextValue === noColorValue ? undefined : nextValue)">
                      <template #trigger="{ selectedOption }">
                        <span class="inline-flex min-w-0 items-center gap-2 text-sm font-normal" v-if="selectedOption">
                          <span class="size-3 shrink-0 rounded-full border" :style="{ backgroundColor: selectedOption.value }" />
                          <span class="truncate">{{ selectedOption.label }}</span>
                        </span>
                      </template>
                      <template #option="{ option }">
                        <span class="inline-flex min-w-0 items-center gap-2 text-sm">
                          <span
                            class="size-3 shrink-0 rounded-full border"
                            :style="{ backgroundColor: option.value === noColorValue ? 'transparent' : option.value }" />
                          <span class="truncate">{{ option.label }}</span>
                        </span>
                      </template>
                    </Select>
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormItem>
                <Label>其他</Label>
                <div class="grid min-h-9 items-center gap-3 rounded-md border px-3 sm:grid-cols-3">
                  <FormField name="isSymmetric" v-slot="{ value, handleChange }" :validate-on-blur="false">
                    <FormItem>
                      <div class="flex h-9 items-center gap-2">
                        <Checkbox :disabled="saveLoading" :model-value="value === true" @update:model-value="(checked) => handleChange(checked === true)" />
                        <FormLabel class="font-normal">对称</FormLabel>
                      </div>
                      <FormMessage />
                    </FormItem>
                  </FormField>

                  <FormField name="isTransitive" v-slot="{ value, handleChange }" :validate-on-blur="false">
                    <FormItem>
                      <div class="flex h-9 items-center gap-2">
                        <Checkbox :disabled="saveLoading" :model-value="value === true" @update:model-value="(checked) => handleChange(checked === true)" />
                        <FormLabel class="font-normal">传递</FormLabel>
                      </div>
                      <FormMessage />
                    </FormItem>
                  </FormField>

                  <FormField name="isCrossGlossaryAllowed" v-slot="{ value, handleChange }" :validate-on-blur="false">
                    <FormItem>
                      <div class="flex h-9 items-center gap-2">
                        <Checkbox :disabled="saveLoading" :model-value="value === true" @update:model-value="(checked) => handleChange(checked === true)" />
                        <FormLabel class="font-normal">跨词汇表</FormLabel>
                      </div>
                      <FormMessage />
                    </FormItem>
                  </FormField>
                </div>
              </FormItem>
            </div>
            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>描述</FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-24" placeholder="说明这个关系类型的语义含义和适用场景" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="closeDialog">取消</Button>
          <Button type="submit" :disabled="saveLoading">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            {{ isEdit ? "更新" : "添加" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/correctness/noUnusedVariables: Vue SFC template bindings are consumed by the Vue compiler.
import { toTypedSchema } from "@vee-validate/zod";
import { CircleHelpIcon, Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { Select, SmartTooltip } from "@/components";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  type GlossaryTermRelationType,
  metadataClient,
  RelationCardinality,
  RelationCategory,
} from "@/ontology/api/om";
import {
  cardinalityOptions,
  categoryOptions,
  customColorOptions,
  defaultGlossaryTermRelationFormValues,
  formValuesFromRelation,
  type GlossaryTermRelationFormValues,
  normalizeRelationFormValues,
} from "./glossary-term-relation-options";

const urlPlaceholder = "http://www.w3.org/2004/02/skos/core#broader";

const props = withDefaults(
  defineProps<{
    existingRelations?: GlossaryTermRelationType[];
  }>(),
  {
    existingRelations: () => [],
  }
);

const emit = defineEmits<{
  saved: [relations: GlossaryTermRelationType[]];
}>();

const open = ref(false);
const saveLoading = ref(false);
const editingRecord = ref<GlossaryTermRelationType>();
const noColorValue = "__none__";
const colorSelectOptions = computed(() => [
  { label: "不设置", value: noColorValue },
  ...customColorOptions,
]);

const formSchema = toTypedSchema(
  z
    .object({
      cardinality: z.nativeEnum(RelationCardinality, {
        message: "请选择基数",
      }),
      category: z.nativeEnum(RelationCategory, {
        message: "请选择分类",
      }),
      color: z
        .union([
          z.enum(["#bc1b06", "#535862", "#107569", "#7839ee", "#4f7a21", "#0e7090", "#e31b54"]),
          z.literal(""),
        ])
        .optional(),
      description: z.string().max(4000, "描述不能超过4000个字符").optional(),
      displayName: z.string().trim().min(1, "请输入显示名称").max(128, "显示名称不能超过128个字符"),
      inverseRelation: z.string().trim().max(128, "逆向关系不能超过128个字符").optional(),
      isCrossGlossaryAllowed: z.boolean(),
      isSymmetric: z.boolean(),
      isTransitive: z.boolean(),
      name: z
        .string()
        .trim()
        .min(1, "请输入名称")
        .max(128, "名称不能超过128个字符")
        .regex(/^[a-zA-Z][a-zA-Z0-9]*$/, "名称必须以英文字母开头，且只能包含英文字母和数字"),
      rdfPredicate: z.string().trim().max(512, "RDF 谓词不能超过512个字符").optional(),
      sourceMax: z
        .number()
        .int("Source Max 必须是整数")
        .min(1, "Source Max 必须大于等于 1")
        .nullish(),
      targetMax: z
        .number()
        .int("Target Max 必须是整数")
        .min(1, "Target Max 必须大于等于 1")
        .nullish(),
    })
    .superRefine((values, context) => {
      if (values.cardinality !== RelationCardinality.Custom) {
        return;
      }

      if (
        values.sourceMax !== null &&
        values.sourceMax !== undefined &&
        !Number.isInteger(values.sourceMax)
      ) {
        context.addIssue({
          code: "custom",
          message: "Source Max 必须是整数",
          path: ["sourceMax"],
        });
      }

      if (
        values.targetMax !== null &&
        values.targetMax !== undefined &&
        !Number.isInteger(values.targetMax)
      ) {
        context.addIssue({
          code: "custom",
          message: "Target Max 必须是整数",
          path: ["targetMax"],
        });
      }
    })
);

const { handleSubmit, resetForm, setFieldError, values } = useForm<GlossaryTermRelationFormValues>({
  initialValues: defaultGlossaryTermRelationFormValues(),
  validationSchema: formSchema,
});

const isEdit = computed(() => Boolean(editingRecord.value));
const rdfPredicateDuplicateNames = computed(() => {
  const predicate = values.rdfPredicate?.trim();
  if (!predicate) {
    return [];
  }

  return props.existingRelations
    .filter((relation) => relation.name !== editingRecord.value?.name)
    .filter((relation) => relation.rdfPredicate?.trim() === predicate)
    .map((relation) => relation.name);
});

const onSubmit = handleSubmit(async (formValues) => {
  if (saveLoading.value) {
    return;
  }

  const relationName = formValues.name.trim();
  if (
    props.existingRelations.some(
      (relation) => relation.name === relationName && relation.name !== editingRecord.value?.name
    )
  ) {
    setFieldError("name", `关系类型名称「${relationName}」已存在`);
    return;
  }

  saveLoading.value = true;
  try {
    const normalized = normalizeRelationFormValues(formValues);
    const updatedRelations = editingRecord.value
      ? props.existingRelations.map((relation) =>
          relation.name === editingRecord.value?.name ? normalized : relation
        )
      : [...props.existingRelations, normalized];

    await metadataClient.api.settings.updateGlossaryTermRelationSettings({
      relationTypes: updatedRelations,
    });
    toast.success(editingRecord.value ? "关系类型已更新" : "关系类型已添加");
    emit("saved", updatedRelations);
    closeDialog();
  } catch (error) {
    toast.error(
      error instanceof Error
        ? error.message
        : editingRecord.value
          ? "更新关系类型失败"
          : "添加关系类型失败"
    );
  } finally {
    saveLoading.value = false;
  }
});

function closeDialog() {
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
  editingRecord.value = undefined;
  resetForm({
    values: defaultGlossaryTermRelationFormValues(),
  });
}

function openCreateDialog() {
  editingRecord.value = undefined;
  resetForm({
    values: defaultGlossaryTermRelationFormValues(),
  });
  open.value = true;
}

function openEditDialog(relation: GlossaryTermRelationType) {
  editingRecord.value = relation;
  resetForm({
    values: formValuesFromRelation(relation),
  });
  open.value = true;
}

function numberInputValue(value: unknown) {
  if (value === null || value === undefined) {
    return "";
  }

  return Number(value);
}

function parseOptionalInteger(value: string | number) {
  if (value === "") {
    return undefined;
  }

  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : undefined;
}

defineExpose({
  openCreateDialog,
  openEditDialog,
});
</script>
