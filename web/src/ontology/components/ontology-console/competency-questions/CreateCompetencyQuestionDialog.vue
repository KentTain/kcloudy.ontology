<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[85vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-2xl">
      <DialogHeader class="shrink-0 border-b px-6 py-5">
        <DialogTitle>{{ editing ? "编辑能力问题" : "新建能力问题" }}</DialogTitle>
        <DialogDescription>
          结构化问题按 类/属性/算子/断言 声明，运行时在当前应用工作区图上判定并通过证据链留痕。
        </DialogDescription>
      </DialogHeader>
      <form class="flex min-h-0 flex-1 flex-col overflow-hidden" @submit.prevent>
        <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-5" data-testid="cq-form">
          <div class="grid gap-4 sm:grid-cols-2">
            <div>
              <Label class="mb-1.5 block text-sm">问题名称 <span class="text-destructive">*</span></Label>
              <Input :model-value="form.name" placeholder="例如：客户清单非空" :disabled="busy" data-testid="cq-name" @update:model-value="(v) => (form.name = String(v))" />
            </div>
            <div>
              <Label class="mb-1.5 block text-sm">说明</Label>
              <Input :model-value="form.description" placeholder="可选" :disabled="busy" @update:model-value="(v) => (form.description = String(v))" />
            </div>
          </div>
          <div class="grid gap-4 sm:grid-cols-2">
            <div>
              <Label class="mb-1.5 block text-sm">查询形态 <span class="text-destructive">*</span></Label>
              <Select
                :options="kindOptions"
                :model-value="form.kind"
                :disabled="busy"
                data-testid="cq-kind"
                @update:model-value="(v) => onKindChange(String(v))"
              />
            </div>
            <div>
              <Label class="mb-1.5 block text-sm">目标类 <span class="text-destructive">*</span></Label>
              <Select
                :options="classOptions"
                :model-value="form.classUri"
                :disabled="busy || classOptions.length === 0"
                empty-text="工作区暂无类，请先建模"
                placeholder="选择目标类"
                data-testid="cq-class"
                @update:model-value="(v) => (form.classUri = String(v))"
              />
            </div>
          </div>
          <template v-if="form.kind !== 'list'">
            <div>
              <Label class="mb-1.5 block text-sm">属性（{{ form.kind === "relationship" ? "须为对象属性 OBJECT" : "过滤属性" }}） <span class="text-destructive">*</span></Label>
              <Select
                :options="propertyOptions"
                :model-value="form.propertyUri"
                :disabled="busy || propertyOptions.length === 0"
                empty-text="工作区暂无属性，请先建模"
                placeholder="选择属性"
                data-testid="cq-property"
                @update:model-value="(v) => (form.propertyUri = String(v))"
              />
            </div>
          </template>
          <template v-if="form.kind === 'filter'">
            <div class="grid gap-4 sm:grid-cols-2">
              <div>
                <Label class="mb-1.5 block text-sm">过滤算子 <span class="text-destructive">*</span></Label>
                <Select :options="operatorOptions" :model-value="form.operator" :disabled="busy" data-testid="cq-operator" @update:model-value="(v) => onOperatorChange(String(v))" />
              </div>
              <div v-if="!isExistenceOperator">
                <Label class="mb-1.5 block text-sm">比较值 <span class="text-destructive">*</span></Label>
                <Input :model-value="form.value" placeholder="属性比较值" :disabled="busy" data-testid="cq-value" @update:model-value="(v) => (form.value = String(v))" />
              </div>
            </div>
          </template>
          <div class="grid gap-4 sm:grid-cols-2">
            <div>
              <Label class="mb-1.5 block text-sm">断言</Label>
              <Select :options="assertionOptions" :model-value="form.assertion" :disabled="busy" data-testid="cq-assertion" @update:model-value="(v) => onAssertionChange(String(v))" />
            </div>
            <div v-if="form.assertion === 'count'">
              <Label class="mb-1.5 block text-sm">期望条数（0-5000） <span class="text-destructive">*</span></Label>
              <Input type="number" :model-value="form.expectedCount ?? ''" :disabled="busy" data-testid="cq-expected-count" @update:model-value="(v) => (form.expectedCount = Number(v))" />
            </div>
          </div>
          <div v-if="form.assertion === 'exact'">
            <Label class="mb-1.5 block text-sm">期望 URI 列表（每行一个，≤5000） <span class="text-destructive">*</span></Label>
            <Textarea :rows="4" :model-value="form.expectedText" placeholder="资源 id / om: 缩写 / 完整 URI，每行一个" :disabled="busy" data-testid="cq-expected" @update:model-value="(v) => (form.expectedText = String(v))" />
          </div>
          <div class="grid gap-4 sm:grid-cols-2">
            <div>
              <Label class="mb-1.5 block text-sm">用途说明</Label>
              <Input :model-value="form.purpose" placeholder="可选，例如：验收必测" :disabled="busy" @update:model-value="(v) => (form.purpose = String(v))" />
            </div>
            <label class="mt-6 flex items-center gap-2 text-sm" data-testid="cq-required">
              <Checkbox v-model="form.required" :disabled="busy" />
              必测（必测未全过时禁止导出报告）
            </label>
          </div>
          <p class="text-sm text-destructive" role="alert" v-if="formError">{{ formError }}</p>
        </div>
        <DialogFooter class="m-0 shrink-0 gap-2 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="busy" @click="close">取消</Button>
          <Button type="button" variant="outline" :disabled="busy" data-testid="cq-save" @click="submit(false)">
            {{ busy ? "处理中…" : "保存" }}
          </Button>
          <Button type="button" :disabled="busy" data-testid="cq-save-run" @click="submit(true)">
            {{ busy ? "处理中…" : "保存并验证" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { computed, ref } from "vue";
import { toast } from "vue-sonner";

import {
  Button,
  Checkbox,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  Input,
  Label,
  Select,
  Textarea,
} from "@/components";
import { getErrorMessage } from "@/framework/utils/feedback";
import {
  type CompetencyAssertion,
  type CompetencyContextItem,
  type CompetencyKind,
  type CompetencyQuestion,
  competencyContext,
  createCompetencyQuestion,
  runCompetencyQuestion,
  updateCompetencyQuestion,
} from "@/ontology/api/governance/workspaceCompetency";

defineOptions({ name: "CreateCompetencyQuestionDialog" });

const props = defineProps<{ application: string }>();

const emit = defineEmits<{ saved: [runToo: boolean] }>();

const open = ref(false);
const busy = ref(false);
const editing = ref<CompetencyQuestion | null>(null);
const formError = ref("");
const classes = ref<CompetencyContextItem[]>([]);
const properties = ref<CompetencyContextItem[]>([]);

const kindOptions = [
  { value: "list", label: "清单（类的实例列表）" },
  { value: "filter", label: "过滤（按属性算子筛选）" },
  { value: "relationship", label: "关系（对象属性目标）" },
];
const operatorOptions = [
  { value: "eq", label: "等于 (eq)" },
  { value: "neq", label: "不等于 (neq)" },
  { value: "contains", label: "包含 (contains)" },
  { value: "gt", label: "大于 (gt)" },
  { value: "gte", label: "大于等于 (gte)" },
  { value: "lt", label: "小于 (lt)" },
  { value: "lte", label: "小于等于 (lte)" },
  { value: "exists", label: "存在取值 (exists)" },
  { value: "missing", label: "无取值 (missing)" },
];
const assertionOptions = [
  { value: "nonempty", label: "非空（结果数 > 0）" },
  { value: "empty", label: "为空（结果数 = 0）" },
  { value: "count", label: "计数等于期望" },
  { value: "exact", label: "精确匹配期望集合" },
];

interface QuestionForm {
  name: string;
  description: string;
  kind: CompetencyKind;
  classUri: string;
  propertyUri: string;
  operator: string;
  value: string;
  assertion: CompetencyAssertion;
  expectedCount: number | null;
  expectedText: string;
  purpose: string;
  required: boolean;
}

const emptyForm = (): QuestionForm => ({
  name: "",
  description: "",
  kind: "list",
  classUri: "",
  propertyUri: "",
  operator: "eq",
  value: "",
  assertion: "nonempty",
  expectedCount: null,
  expectedText: "",
  purpose: "",
  required: false,
});

const form = ref<QuestionForm>(emptyForm());

const isExistenceOperator = computed(
  () => form.value.operator === "exists" || form.value.operator === "missing"
);
const classOptions = computed(() =>
  classes.value.map((item) => ({ value: item.uri, label: `${item.label}（${item.name}）` }))
);
const propertyOptions = computed(() => {
  const pool =
    form.value.kind === "relationship"
      ? properties.value.filter((item) => item.propertyType === "OBJECT")
      : properties.value;
  return pool.map((item) => ({ value: item.uri, label: `${item.label}（${item.name}）` }));
});

async function loadContext(application: string): Promise<void> {
  const ctx = await competencyContext(application);
  classes.value = ctx.classes;
  properties.value = ctx.properties;
}

async function openCreateDialog(application: string): Promise<void> {
  editing.value = null;
  form.value = emptyForm();
  formError.value = "";
  open.value = true;
  try {
    await loadContext(application);
  } catch (cause) {
    formError.value = getErrorMessage(cause, "工作区上下文加载失败");
  }
}

async function openEditDialog(application: string, target: CompetencyQuestion): Promise<void> {
  editing.value = target;
  form.value = {
    name: target.name,
    description: target.description ?? "",
    kind: target.kind ?? "list",
    classUri: target.classUri ?? "",
    propertyUri: target.propertyUri ?? "",
    operator: target.operator ?? "eq",
    value: target.value ?? "",
    assertion: target.assertion ?? "nonempty",
    expectedCount: target.expectedCount ?? null,
    expectedText: Array.isArray(target.expected) ? (target.expected as string[]).join("\n") : "",
    purpose: target.purpose ?? "",
    required: Boolean(target.required),
  };
  formError.value = "";
  open.value = true;
  try {
    await loadContext(application);
  } catch (cause) {
    formError.value = getErrorMessage(cause, "工作区上下文加载失败");
  }
}

function onKindChange(value: string): void {
  form.value.kind = value as CompetencyKind;
  if (value === "list") {
    form.value.propertyUri = "";
    form.value.operator = "eq";
  }
  if (value === "relationship") {
    form.value.operator = "eq";
  }
}

function onOperatorChange(value: string): void {
  form.value.operator = value;
  if (value === "exists" || value === "missing") {
    form.value.value = "";
  }
}

function onAssertionChange(value: string): void {
  form.value.assertion = value as CompetencyAssertion;
  if (value !== "exact") form.value.expectedText = "";
  if (value !== "count") form.value.expectedCount = null;
}

function validate(): string {
  if (!form.value.name.trim()) return "问题名称必填。";
  if (!form.value.classUri) return "目标类必填（工作区需已建模）。";
  if (form.value.kind !== "list" && !form.value.propertyUri) return "属性必填。";
  if (form.value.kind === "filter" && !isExistenceOperator.value && !form.value.value.trim()) {
    return "过滤算子须提供比较值。";
  }
  if (
    form.value.kind === "filter" &&
    ["gt", "gte", "lt", "lte"].includes(form.value.operator) &&
    Number.isNaN(Number(form.value.value))
  ) {
    return "数值算子的比较值须为可解析数字。";
  }
  if (form.value.assertion === "count") {
    const count = form.value.expectedCount;
    if (count === null || !Number.isInteger(count) || count < 0 || count > 5000) {
      return "期望条数须为 0-5000 整数。";
    }
  }
  if (form.value.assertion === "exact" && !form.value.expectedText.trim()) {
    return "精确匹配断言须提供期望 URI 列表。";
  }
  return "";
}

async function submit(runAfterSave: boolean): Promise<void> {
  if (busy.value) return;
  const invalid = validate();
  if (invalid) {
    formError.value = invalid;
    return;
  }
  busy.value = true;
  formError.value = "";
  const application = props.application;
  try {
    const payload = {
      name: form.value.name.trim(),
      description: form.value.description.trim() || null,
      kind: form.value.kind,
      classUri: form.value.classUri,
      propertyUri: form.value.kind === "list" ? null : form.value.propertyUri,
      operator: form.value.kind === "filter" ? form.value.operator : null,
      value: form.value.kind === "filter" && !isExistenceOperator.value ? form.value.value : null,
      assertion: form.value.assertion,
      expectedCount: form.value.assertion === "count" ? form.value.expectedCount : null,
      expected:
        form.value.assertion === "exact"
          ? form.value.expectedText
              .split("\n")
              .map((line) => line.trim())
              .filter(Boolean)
          : null,
      purpose: form.value.purpose.trim() || null,
      required: form.value.required,
    };
    let saved: CompetencyQuestion;
    if (editing.value) {
      saved = await updateCompetencyQuestion(application, editing.value.id, {
        ...payload,
        expectedVersion: editing.value.version,
      });
    } else {
      saved = await createCompetencyQuestion(application, payload);
    }
    toast.success(editing.value ? "能力问题已保存" : "能力问题已创建");
    if (runAfterSave) {
      await runCompetencyQuestion(application, saved.id);
      toast.success("验证已运行");
    }
    open.value = false;
    emit("saved", runAfterSave);
  } catch (cause) {
    formError.value = getErrorMessage(cause, "保存失败");
  } finally {
    busy.value = false;
  }
}

function close(): void {
  open.value = false;
}

function handleOpenChange(value: boolean): void {
  if (!value) close();
}

defineExpose({ openCreateDialog, openEditDialog });
</script>
