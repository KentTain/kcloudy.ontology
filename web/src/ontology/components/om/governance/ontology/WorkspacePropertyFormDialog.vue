<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>{{ isEdit ? "编辑属性" : "新建属性" }}</DialogTitle>
        <DialogDescription>
          OWL 属性写入工作区持久图：数据属性（DATATYPE）取值内置类型，对象属性（OBJECT）关联到类。
        </DialogDescription>
      </DialogHeader>

      <form class="grid gap-4" @submit="onSubmit">
        <FormField v-slot="{ componentField }" name="name" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 名称</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="例如 totalAmount" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="label" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 显示名</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="例如 总金额" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="comment" :validate-on-blur="false">
          <FormItem>
            <FormLabel>注释</FormLabel>
            <FormControl>
              <Textarea
                v-bind="componentField"
                class="min-h-16"
                placeholder="属性的业务含义"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="propertyType" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 属性类型</FormLabel>
            <FormControl>
              <RadioGroup
                v-model="propertyType"
                class="flex gap-4"
                :disabled="saving"
                @update:model-value="onPropertyTypeChange">
                <div class="flex items-center gap-2">
                  <RadioGroupItem value="DATATYPE" id="ptype-datatype" />
                  <label for="ptype-datatype" class="cursor-pointer text-sm">数据属性 (DATATYPE)</label>
                </div>
                <div class="flex items-center gap-2">
                  <RadioGroupItem value="OBJECT" id="ptype-object" />
                  <label for="ptype-object" class="cursor-pointer text-sm">对象属性 (OBJECT)</label>
                </div>
              </RadioGroup>
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="domain" :validate-on-blur="false">
          <FormItem>
            <FormLabel>定义域（类）</FormLabel>
            <FormControl>
              <UniversalSelect
                v-model="selectedDomains"
                multiple
                clearable
                label-key="label"
                value-key="id"
                empty-text="暂无可选类"
                placeholder="属性可作用的类（可多选）"
                :options="props.classOptions"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="range" :validate-on-blur="false">
          <FormItem>
            <FormLabel>值域（{{ propertyType === "OBJECT" ? "目标类" : "内置类型" }}）</FormLabel>
            <FormControl>
              <UniversalSelect
                v-if="propertyType === 'OBJECT'"
                v-model="selectedObjectRanges"
                multiple
                clearable
                label-key="label"
                value-key="id"
                empty-text="暂无可选类"
                placeholder="属性可指向的类（可多选）"
                :options="props.classOptions"
                :disabled="saving" />
              <UniversalSelect
                v-else
                v-model="selectedDatatypeRange"
                clearable
                empty-text="暂无类型"
                placeholder="取值类型"
                :options="XSD_TYPE_OPTIONS"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="glossaryTerms">
          <FormItem>
            <FormLabel>业务术语</FormLabel>
            <FormControl>
              <GlossaryTermPicker
                empty-text="暂无可选术语"
                placeholder="绑定业务术语（可多选）"
                :disabled="saving"
                v-model="selectedTerms" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <DialogFooter>
          <Button type="button" variant="outline" :disabled="saving" @click="close">取消</Button>
          <Button type="submit" :disabled="saving">
            <Loader2Icon v-if="saving" class="size-4 animate-spin" />
            保存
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
import { ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { UniversalSelect } from "@/components";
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
import { Input } from "@/components/ui/input";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Textarea } from "@/components/ui/textarea";
import {
  createWorkspaceProperty,
  updateWorkspaceProperty,
  type WorkspaceClass,
  type WorkspaceProperty,
  type WorkspacePropertyPayload,
} from "@/ontology/api/governance/workspaceModel";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";

defineOptions({ name: "WorkspacePropertyFormDialog" });

const emit = defineEmits<{ saved: [] }>();

const props = defineProps<{
  /** 类选项（供定义域/对象值域下拉），面板传入已加载列表 */
  classOptions: WorkspaceClass[];
}>();

const XSD_TYPE_OPTIONS = [
  { label: "string", value: "http://www.w3.org/2001/XMLSchema#string" },
  { label: "boolean", value: "http://www.w3.org/2001/XMLSchema#boolean" },
  { label: "integer", value: "http://www.w3.org/2001/XMLSchema#integer" },
  { label: "decimal", value: "http://www.w3.org/2001/XMLSchema#decimal" },
  { label: "date", value: "http://www.w3.org/2001/XMLSchema#date" },
  { label: "dateTime", value: "http://www.w3.org/2001/XMLSchema#dateTime" },
];

const open = ref(false);
const saving = ref(false);
const isEdit = ref(false);
const editing = ref<WorkspaceProperty | null>(null);
const propertyType = ref<"DATATYPE" | "OBJECT">("DATATYPE");
const selectedDomains = ref<WorkspaceClass[]>([]);
const selectedObjectRanges = ref<WorkspaceClass[]>([]);
const selectedDatatypeRange = ref<{ label: string; value: string } | null>(null);
const selectedTerms = ref<TagLabelOption[]>([]);

const schema = z.object({
  name: z.string().min(1, "名称必填"),
  label: z.string().min(1, "显示名必填"),
  comment: z.string().optional(),
});

const form = useForm({
  validationSchema: toTypedSchema(schema),
  initialValues: { name: "", label: "", comment: "" },
});

function onPropertyTypeChange() {
  selectedObjectRanges.value = [];
  selectedDatatypeRange.value = null;
}

function openCreateDialog() {
  isEdit.value = false;
  editing.value = null;
  propertyType.value = "DATATYPE";
  selectedDomains.value = [];
  selectedObjectRanges.value = [];
  selectedDatatypeRange.value = null;
  selectedTerms.value = [];
  form.resetForm({ values: { name: "", label: "", comment: "" } });
  open.value = true;
}

function openEditDialog(target: WorkspaceProperty) {
  isEdit.value = true;
  editing.value = target;
  propertyType.value = target.propertyType;
  selectedDomains.value = props.classOptions.filter((item) => target.domain.includes(item.id));
  selectedTerms.value = (target.glossaryTerms ?? []).map((term) => ({
    label: term.name || term.fqn || term.id,
    raw: { id: term.id },
    tag: { name: term.name ?? term.id, source: "Glossary", tagFQN: term.fqn ?? term.id },
    value: term.fqn ?? term.id,
  }));
  if (target.propertyType === "OBJECT") {
    selectedObjectRanges.value = props.classOptions.filter((item) =>
      target.range.includes(item.id)
    );
    selectedDatatypeRange.value = null;
  } else {
    selectedObjectRanges.value = [];
    const matched = XSD_TYPE_OPTIONS.find((option) => target.range[0] === option.value);
    selectedDatatypeRange.value = matched ?? null;
  }
  form.resetForm({
    values: { name: target.name, label: target.label, comment: target.comment ?? "" },
  });
  open.value = true;
}

function close() {
  open.value = false;
}

function handleOpenChange(value: boolean) {
  if (!value) {
    close();
  }
}

const onSubmit = form.handleSubmit(async (values) => {
  const range =
    propertyType.value === "OBJECT"
      ? selectedObjectRanges.value.map((item) => item.id)
      : selectedDatatypeRange.value
        ? [selectedDatatypeRange.value.value]
        : [];
  saving.value = true;
  try {
    const payload: WorkspacePropertyPayload = {
      name: values.name,
      label: values.label,
      comment: values.comment || null,
      propertyType: propertyType.value,
      domain: selectedDomains.value.map((item) => item.id),
      range,
      glossaryTerms: selectedTerms.value
        .map((option) => (option.raw as { id?: string } | undefined)?.id)
        .filter((id): id is string => Boolean(id))
        .map((id) => ({ id })),
    };
    if (isEdit.value && editing.value) {
      await updateWorkspaceProperty(editing.value.id, {
        ...payload,
        expectedVersion: editing.value.version,
      });
    } else {
      await createWorkspaceProperty(payload);
    }
    toast.success(isEdit.value ? "属性已更新" : "属性已创建");
    open.value = false;
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "保存失败");
  } finally {
    saving.value = false;
  }
});

defineExpose({ openCreateDialog, openEditDialog });
</script>
