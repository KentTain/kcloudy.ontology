<template>
  <div class="grid gap-4">
    <div class="flex items-center justify-between">
      <div>
        <h3 class="text-sm font-medium">语义规则</h3>
        <p class="text-xs text-muted-foreground">定义基于元数据字段的语义约束规则。</p>
      </div>
      <Button type="button" variant="outline" :disabled="disabled || editingIndex !== null" @click="addSemanticRule">
        <PlusIcon class="size-4" />
        添加语义规则
      </Button>
    </div>

    <div class="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground" v-if="rules.length === 0">暂无语义规则</div>

    <div class="overflow-hidden rounded-md border" v-for="(rule, index) in rules" :key="ruleIds[index] ?? index">
      <div class="flex items-start justify-between gap-3 bg-muted/30 px-4 py-3" v-if="editingIndex !== index">
        <div class="flex min-w-0 gap-3">
          <Switch
            class="mt-0.5"
            :disabled="disabled"
            :model-value="rule.enabled !== false"
            @update:model-value="(value) => updateRule(index, { enabled: value === true })" />
          <div class="min-w-0">
            <div class="flex items-center gap-2">
              <p class="truncate text-sm font-medium">{{ rule.name || `未命名语义规则 ${index + 1}` }}</p>
            </div>
            <p class="mt-1 line-clamp-2 text-xs text-muted-foreground">{{ rule.description || "暂无描述" }}</p>
          </div>
        </div>
        <div class="flex shrink-0 items-center gap-1">
          <Button size="icon" type="button" variant="ghost" :disabled="disabled" @click="editSemanticRule(index)">
            <SquarePenIcon class="size-4" />
            <span class="sr-only">编辑语义规则</span>
          </Button>
          <Button size="icon" type="button" variant="ghost" :disabled="disabled" @click="removeSemanticRule(index)">
            <Trash2Icon class="size-4 text-destructive" />
            <span class="sr-only">删除语义规则</span>
          </Button>
        </div>
      </div>

      <div class="grid gap-4 px-4 py-4" v-if="editingIndex === index">
        <div class="grid gap-3 md:grid-cols-2">
          <label class="grid gap-2 text-sm">
            <span>
              <span class="text-destructive">*</span>
              名称
            </span>
            <Input
              placeholder="输入语义规则名称"
              :disabled="disabled"
              :model-value="rule.name"
              @update:model-value="(value) => updateRule(index, { name: String(value) })" />
          </label>
          <label class="grid gap-2 text-sm">
            <span>状态</span>
            <div class="flex h-9 items-center gap-2 rounded-md border px-3">
              <Switch
                :disabled="disabled"
                :model-value="rule.enabled !== false"
                @update:model-value="(value) => updateRule(index, { enabled: value === true })" />
              <span class="text-sm text-muted-foreground">保存后参与契约校验</span>
            </div>
          </label>
        </div>

        <label class="grid gap-2 text-sm">
          <span>
            <span class="text-destructive">*</span>
            描述
          </span>
          <Textarea
            class="min-h-18"
            placeholder="描述这条语义规则的业务含义"
            :disabled="disabled"
            :model-value="rule.description"
            @update:model-value="(value) => updateRule(index, { description: String(value) })" />
        </label>

        <div class="grid gap-3">
          <div class="flex items-center justify-between">
            <div>
              <h4 class="text-sm font-medium">
                <span class="text-destructive">*</span>
                规则
              </h4>
              <p class="text-xs text-muted-foreground pl-1 mt-1">多个条件之间使用 AND 关系，字段变化后会联动重置操作符和值。</p>
            </div>
            <Button size="sm" type="button" variant="outline" :disabled="disabled" @click="addCondition(index)">
              <PlusIcon class="size-4" />
              添加规则
            </Button>
          </div>

          <div class="grid gap-2">
            <div class="grid gap-2 rounded-md bg-muted p-3" v-for="(condition, conditionIndex) in conditionsFor(index)" :key="condition.id">
              <div class="grid gap-2 md:grid-cols-[1fr_1fr_1.4fr_auto]">
                <Select
                  :disabled="disabled"
                  :model-value="condition.field"
                  @update:model-value="(value) => updateConditionField(index, conditionIndex, String(value))">
                  <SelectTrigger class="w-full bg-white">
                    <SelectValue placeholder="选择字段" />
                  </SelectTrigger>
                  <SelectContent class="max-h-70 overflow-y-auto">
                    <SelectItem v-for="field in semanticFieldOptions" :key="field.value" :value="field.value">
                      {{ field.label }}
                    </SelectItem>
                  </SelectContent>
                </Select>

                <Select
                  :disabled="disabled"
                  :model-value="condition.operator"
                  @update:model-value="(value) => updateCondition(index, conditionIndex, { operator: String(value), value: defaultConditionValue(fieldConfig(condition.field)?.type, String(value)) })">
                  <SelectTrigger class="w-full bg-white">
                    <SelectValue placeholder="选择操作符" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem v-for="operator in operatorOptions(condition.field)" :key="operator.value" :value="operator.value">
                      {{ operator.label }}
                    </SelectItem>
                  </SelectContent>
                </Select>

                <Select
                  v-if="fieldConfig(condition.field)?.type === 'boolean'"
                  :disabled="disabled || operatorHasNoValue(condition.operator)"
                  :model-value="String(condition.value ?? 'true')"
                  @update:model-value="(value) => updateCondition(index, conditionIndex, { value: value === 'true' })">
                  <SelectTrigger class="bg-white">
                    <SelectValue placeholder="选择值" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="true">是</SelectItem>
                    <SelectItem value="false">否</SelectItem>
                  </SelectContent>
                </Select>
                <div class="grid gap-2 md:grid-cols-2" v-else-if="isRangeOperator(condition.operator)">
                  <Input
                    class="bg-white"
                    placeholder="开始值"
                    :disabled="disabled"
                    :model-value="rangeValue(condition, 0)"
                    :type="fieldConfig(condition.field)?.type === 'date' ? 'date' : 'number'"
                    @update:model-value="(value) => updateRangeCondition(index, conditionIndex, 0, String(value))" />
                  <Input
                    class="bg-white"
                    placeholder="结束值"
                    :disabled="disabled"
                    :model-value="rangeValue(condition, 1)"
                    :type="fieldConfig(condition.field)?.type === 'date' ? 'date' : 'number'"
                    @update:model-value="(value) => updateRangeCondition(index, conditionIndex, 1, String(value))" />
                </div>
                <UniversalSelect
                  class="bg-white"
                  clearable
                  empty-text="暂无选项"
                  label-key="label"
                  placeholder="请选择值"
                  value-key="value"
                  v-else-if="usesSelectControl(condition)"
                  :disabled="disabled || operatorHasNoValue(condition.operator)"
                  :loading="semanticOptionsLoading(condition.field)"
                  :model-value="semanticSelectModel(condition)"
                  :multiple="conditionAllowsMultiple(condition)"
                  :options="semanticOptions(condition.field)"
                  @search="(query) => searchSemanticOptions(condition.field, query)"
                  @update:model-value="(value) => updateConditionValueFromOption(index, conditionIndex, value)" />
                <Input
                  class="bg-white"
                  v-else
                  :disabled="disabled || operatorHasNoValue(condition.operator)"
                  :model-value="String(condition.value ?? '')"
                  :placeholder="valuePlaceholder(condition)"
                  :type="fieldConfig(condition.field)?.type === 'number' ? 'number' : fieldConfig(condition.field)?.type === 'date' ? 'date' : 'text'"
                  @update:model-value="(value) => updateCondition(index, conditionIndex, { value: String(value) })" />

                <Button
                  class="hover:bg-white"
                  size="icon"
                  type="button"
                  variant="ghost"
                  :disabled="disabled || conditionsFor(index).length <= 1"
                  @click="removeCondition(index, conditionIndex)">
                  <Trash2Icon class="size-4 text-destructive" />
                  <span class="sr-only">删除规则条件</span>
                </Button>
              </div>
            </div>
          </div>
        </div>

        <div class="flex justify-end gap-2 pt-3">
          <Button type="button" variant="outline" :disabled="disabled" @click="editingIndex = null">取消</Button>
          <Button type="button" :disabled="disabled || !canSave(rule)" @click="saveSemanticRule">保存</Button>
        </div>
      </div>

      <div class="px-4 py-4" v-else>
        <pre class="max-h-36 overflow-auto rounded-md bg-muted p-3 text-xs leading-5 text-muted-foreground" v-if="rule.rule">{{ rule.rule }}</pre>
        <p class="rounded-md border border-dashed px-3 py-4 text-center text-sm text-muted-foreground" v-else>暂无规则</p>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { PlusIcon, SquarePenIcon, Trash2Icon } from "lucide-vue-next";
import { nextTick, ref, watch } from "vue";
import { UniversalSelect } from "@/components";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { type MetadataAsset, metadataClient } from "@/ontology/api/om";

export interface ContractSemanticRuleFormValue {
  description: string;
  enabled: boolean;
  jsonTree?: string;
  name: string;
  rule: string;
}

type SemanticFieldType = "boolean" | "date" | "number" | "select" | "tags" | "text";

interface SemanticFieldOption {
  label: string;
  type: SemanticFieldType;
  value: string;
}

interface OperatorOption {
  label: string;
  value: string;
}

interface SemanticCondition {
  field: string;
  id: string;
  operator: string;
  value: boolean | string | string[];
}

interface SemanticValueOption {
  label: string;
  value: string;
}

interface SemanticOptionState {
  loading: boolean;
  options: SemanticValueOption[];
}

const props = withDefaults(
  defineProps<{
    disabled?: boolean;
    modelValue: ContractSemanticRuleFormValue[];
  }>(),
  {
    disabled: false,
  }
);

const emit = defineEmits<{
  "update:modelValue": [value: ContractSemanticRuleFormValue[]];
}>();

const editingIndex = ref<number | null>(null);
const conditionDrafts = ref<Record<number, SemanticCondition[]>>({});

const rules = ref<ContractSemanticRuleFormValue[]>([]);
const ruleIds = ref<string[]>([]);
const semanticOptionStates = ref<Record<string, SemanticOptionState>>({});

const semanticFieldOptions: SemanticFieldOption[] = [
  { label: "显示名称", type: "select", value: "displayName" },
  { label: "描述", type: "text", value: "description" },
  { label: "所有者", type: "select", value: "owners.fullyQualifiedName" },
  { label: "实体状态", type: "select", value: "entityStatus" },
  { label: "标签", type: "tags", value: "tags.tagFQN" },
  { label: "术语", type: "tags", value: "glossaryTerm.tagFQN" },
  { label: "分级", type: "tags", value: "tier.tagFQN" },
  { label: "域", type: "select", value: "domains.fullyQualifiedName" },
  {
    label: "数据产品",
    type: "select",
    value: "dataProducts.fullyQualifiedName",
  },
  { label: "更新时间", type: "date", value: "updatedAt" },
  { label: "更新人", type: "select", value: "updatedBy" },
  { label: "版本", type: "number", value: "version" },
];

const textOperators: OperatorOption[] = [
  { label: "包含", value: "like" },
  { label: "不包含", value: "not_like" },
  { label: "为空", value: "is_null" },
  { label: "不为空", value: "is_not_null" },
];
const selectOperators: OperatorOption[] = [
  { label: "是", value: "select_equals" },
  { label: "不是", value: "select_not_equals" },
  { label: "包含任一", value: "select_any_in" },
  { label: "不包含任一", value: "select_not_any_in" },
  { label: "为空", value: "is_null" },
  { label: "不为空", value: "is_not_null" },
];
const tagOperators: OperatorOption[] = [
  { label: "包含", value: "array_contains" },
  { label: "不包含", value: "array_not_contains" },
];
const numberOperators: OperatorOption[] = [
  { label: "等于", value: "equal" },
  { label: "不等于", value: "not_equal" },
  { label: "小于", value: "less" },
  { label: "小于等于", value: "less_or_equal" },
  { label: "大于", value: "greater" },
  { label: "大于等于", value: "greater_or_equal" },
];
const dateOperators: OperatorOption[] = [
  { label: "介于", value: "between" },
  { label: "不介于", value: "not_between" },
  { label: "早于", value: "less" },
  { label: "早于或等于", value: "less_or_equal" },
  { label: "晚于", value: "greater" },
  { label: "晚于或等于", value: "greater_or_equal" },
];
const booleanOperators: OperatorOption[] = [
  { label: "是", value: "equal" },
  { label: "不是", value: "not_equal" },
];
const statusOptions: SemanticValueOption[] = [
  { label: "Approved", value: "Approved" },
  { label: "Archived", value: "Archived" },
  { label: "Deprecated", value: "Deprecated" },
  { label: "Draft", value: "Draft" },
  { label: "In Review", value: "In Review" },
  { label: "Rejected", value: "Rejected" },
  { label: "Unprocessed", value: "Unprocessed" },
];

watch(
  () => props.modelValue,
  (value) => {
    rules.value = normalizeRules(value);
    ensureRuleIds(rules.value.length);
  },
  { immediate: true }
);

function addSemanticRule() {
  const nextRules = [...rules.value, defaultSemanticRule()];
  ruleIds.value = [...ruleIds.value, createStableId()];
  emitRules(nextRules);
  void nextTick(() => editSemanticRule(nextRules.length - 1));
}

function editSemanticRule(index: number) {
  const conditions = conditionsFromRule(rules.value[index]);
  conditionDrafts.value = {
    ...conditionDrafts.value,
    [index]: conditions,
  };
  editingIndex.value = index;
  for (const condition of conditions) {
    if (usesSelectControl(condition)) {
      void searchSemanticOptions(condition.field, "");
    }
  }
}

function saveSemanticRule() {
  editingIndex.value = null;
}

function removeSemanticRule(index: number) {
  const nextRules = rules.value.filter((_item, itemIndex) => itemIndex !== index);
  const nextDrafts: Record<number, SemanticCondition[]> = {};
  for (const [key, value] of Object.entries(conditionDrafts.value)) {
    const numericKey = Number(key);
    if (numericKey < index) {
      nextDrafts[numericKey] = value;
    } else if (numericKey > index) {
      nextDrafts[numericKey - 1] = value;
    }
  }
  conditionDrafts.value = nextDrafts;
  ruleIds.value = ruleIds.value.filter((_id, itemIndex) => itemIndex !== index);
  editingIndex.value = null;
  emitRules(nextRules);
}

function updateRule(index: number, patch: Partial<ContractSemanticRuleFormValue>) {
  const nextRules = [...rules.value];
  nextRules[index] = {
    ...defaultSemanticRule(),
    ...nextRules[index],
    ...patch,
  };
  emitRules(nextRules);
}

function addCondition(ruleIndex: number) {
  const nextConditions = [...conditionsFor(ruleIndex), defaultCondition()];
  setRuleConditions(ruleIndex, nextConditions);
}

function removeCondition(ruleIndex: number, conditionIndex: number) {
  const nextConditions = conditionsFor(ruleIndex).filter(
    (_item, index) => index !== conditionIndex
  );
  setRuleConditions(ruleIndex, nextConditions.length ? nextConditions : [defaultCondition()]);
}

function updateConditionField(ruleIndex: number, conditionIndex: number, field: string) {
  const config = fieldConfig(field);
  const operator = defaultOperator(config?.type);
  updateCondition(ruleIndex, conditionIndex, {
    field,
    operator,
    value: defaultConditionValue(config?.type, operator),
  });
  if (config && config.type !== "text" && config.type !== "number" && config.type !== "date") {
    void searchSemanticOptions(field, "");
  }
}

function updateCondition(
  ruleIndex: number,
  conditionIndex: number,
  patch: Partial<SemanticCondition>
) {
  const nextConditions = conditionsFor(ruleIndex).map((condition, index) =>
    index === conditionIndex ? { ...condition, ...patch } : condition
  );
  setRuleConditions(ruleIndex, nextConditions);
}

function setRuleConditions(ruleIndex: number, conditions: SemanticCondition[]) {
  conditionDrafts.value = {
    ...conditionDrafts.value,
    [ruleIndex]: conditions,
  };
  const rule = buildRule(conditions);
  updateRule(ruleIndex, {
    jsonTree: JSON.stringify({
      combinator: "and",
      conditions,
      version: 1,
    }),
    rule,
  });
}

function conditionsFor(index: number) {
  return conditionDrafts.value[index] ?? conditionsFromRule(rules.value[index]);
}

function canSave(rule: ContractSemanticRuleFormValue) {
  return (
    rule.name.trim() &&
    rule.description.trim() &&
    rule.rule.trim() &&
    rule.rule !== "{}" &&
    rule.rule !== '""'
  );
}

function fieldConfig(field: string) {
  return semanticFieldOptions.find((item) => item.value === field);
}

function operatorOptions(field: string) {
  const type = fieldConfig(field)?.type;
  if (type === "tags") {
    return tagOperators;
  }
  if (type === "boolean") {
    return booleanOperators;
  }
  if (type === "date") {
    return dateOperators;
  }
  if (type === "number") {
    return numberOperators;
  }
  if (field === "entityStatus") {
    return selectOperators.filter(
      (option) => option.value === "select_equals" || option.value === "select_not_equals"
    );
  }
  if (type === "select") {
    return selectOperators;
  }
  return textOperators;
}

function defaultOperator(type?: SemanticFieldType) {
  if (type === "tags") {
    return "array_contains";
  }
  if (type === "select") {
    return "select_equals";
  }
  if (type === "date") {
    return "between";
  }
  return "equal";
}

function defaultConditionValue(type: SemanticFieldType | undefined, operator: string) {
  if (type === "boolean") {
    return true;
  }
  if (type === "tags" || operator === "select_any_in" || operator === "select_not_any_in") {
    return [];
  }
  if (isRangeOperator(operator)) {
    return ["", ""];
  }
  return "";
}

function operatorHasNoValue(operator: string) {
  return operator === "is_null" || operator === "is_not_null";
}

function isRangeOperator(operator: string) {
  return operator === "between" || operator === "not_between";
}

function valuePlaceholder(condition: SemanticCondition) {
  const type = fieldConfig(condition.field)?.type;
  if (operatorHasNoValue(condition.operator)) {
    return "该操作符不需要填写值";
  }
  if (condition.operator === "select_any_in" || condition.operator === "select_not_any_in") {
    return "多个值使用逗号分隔";
  }
  if (type === "tags") {
    return "请输入标签、术语或分级路径";
  }
  return "请输入值";
}

function usesSelectControl(condition: SemanticCondition) {
  const type = fieldConfig(condition.field)?.type;
  return (
    type === "select" ||
    type === "tags" ||
    condition.operator === "select_any_in" ||
    condition.operator === "select_not_any_in"
  );
}

function conditionAllowsMultiple(condition: SemanticCondition) {
  return (
    fieldConfig(condition.field)?.type === "tags" ||
    condition.operator === "select_any_in" ||
    condition.operator === "select_not_any_in"
  );
}

function semanticSelectModel(condition: SemanticCondition) {
  const values = arrayValue(condition.value);
  if (conditionAllowsMultiple(condition)) {
    return values.map((value) => optionFromValue(condition.field, value));
  }
  const value = values[0];
  return value ? optionFromValue(condition.field, value) : null;
}

function updateConditionValueFromOption(
  ruleIndex: number,
  conditionIndex: number,
  value: SemanticValueOption | SemanticValueOption[] | null
) {
  if (Array.isArray(value)) {
    updateCondition(ruleIndex, conditionIndex, {
      value: value.map((option) => option.value),
    });
    return;
  }
  updateCondition(ruleIndex, conditionIndex, {
    value: value?.value ?? "",
  });
}

function semanticOptions(field: string) {
  if (field === "entityStatus") {
    return statusOptions;
  }
  return semanticOptionStates.value[field]?.options ?? [];
}

function semanticOptionsLoading(field: string) {
  return semanticOptionStates.value[field]?.loading ?? false;
}

function optionFromValue(field: string, value: string): SemanticValueOption {
  return (
    semanticOptions(field).find((option) => option.value === value) ?? {
      label: value,
      value,
    }
  );
}

function updateRangeCondition(
  ruleIndex: number,
  conditionIndex: number,
  valueIndex: number,
  value: string
) {
  const current = conditionsFor(ruleIndex)[conditionIndex];
  const nextValue = arrayValue(current?.value ?? "");
  nextValue[valueIndex] = value;
  updateCondition(ruleIndex, conditionIndex, { value: nextValue });
}

function rangeValue(condition: SemanticCondition, index: number) {
  return arrayValue(condition.value)[index] ?? "";
}

async function searchSemanticOptions(field: string, query: string) {
  if (field === "entityStatus" || !usesSelectField(field)) {
    return;
  }

  setSemanticOptionState(field, { loading: true });
  try {
    const options =
      field === "tier.tagFQN"
        ? await searchTierOptions(query)
        : await searchExploreOptions(field, query);
    setSemanticOptionState(field, { loading: false, options });
  } catch {
    setSemanticOptionState(field, { loading: false, options: [] });
  }
}

function setSemanticOptionState(field: string, patch: Partial<SemanticOptionState>) {
  semanticOptionStates.value = {
    ...semanticOptionStates.value,
    [field]: Object.assign(
      { loading: false, options: [] },
      semanticOptionStates.value[field],
      patch
    ),
  };
}

function usesSelectField(field: string) {
  const type = fieldConfig(field)?.type;
  return type === "select" || type === "tags";
}

async function searchTierOptions(query: string): Promise<SemanticValueOption[]> {
  const response = await metadataClient.api.categories.listTags({
    limit: 50,
    parent: "Tier",
  });
  const normalizedQuery = query.trim().toLowerCase();
  return response.data
    .map((tag) => ({
      label: tag.fullyQualifiedName || tag.displayName || tag.name,
      value: tag.fullyQualifiedName || tag.name,
    }))
    .filter(
      (option) =>
        option.value &&
        (!normalizedQuery ||
          option.label.toLowerCase().includes(normalizedQuery) ||
          option.value.toLowerCase().includes(normalizedQuery))
    );
}

async function searchExploreOptions(field: string, query: string): Promise<SemanticValueOption[]> {
  const response = await metadataClient.api.explore.search<MetadataAsset>({
    fetchSource: true,
    index: searchIndexForField(field),
    query: query.trim() ? `*${query.trim()}*` : "*",
    queryFilter: queryFilterForField(field),
    size: 20,
  });
  return response.hits.hits
    .map((hit) => optionFromAsset(field, hit._source))
    .filter((option): option is SemanticValueOption => Boolean(option?.value));
}

function searchIndexForField(field: string) {
  if (field === "owners.fullyQualifiedName" || field === "updatedBy") {
    return ["user", "team"];
  }
  if (field === "tags.tagFQN") {
    return "tag";
  }
  if (field === "glossaryTerm.tagFQN") {
    return "glossaryTerm";
  }
  if (field === "domains.fullyQualifiedName") {
    return "domain";
  }
  if (field === "dataProducts.fullyQualifiedName") {
    return "dataProduct";
  }
  return "dataAsset";
}

function queryFilterForField(field: string) {
  if (field !== "tags.tagFQN") {
    return undefined;
  }
  return {
    query: {
      bool: {
        must_not: [
          { wildcard: { fullyQualifiedName: "Certification.*" } },
          { wildcard: { fullyQualifiedName: "Tier.*" } },
        ],
      },
    },
  };
}

function optionFromAsset(field: string, asset: MetadataAsset): SemanticValueOption | undefined {
  const value =
    field === "displayName"
      ? asset.displayName || asset.name || asset.fullyQualifiedName
      : asset.fullyQualifiedName || asset.name || asset.displayName;
  if (!value) {
    return undefined;
  }
  return {
    label: asset.displayName || asset.name || asset.fullyQualifiedName || value,
    value,
  };
}

function emitRules(nextRules: ContractSemanticRuleFormValue[]) {
  rules.value = normalizeRules(nextRules);
  ensureRuleIds(rules.value.length);
  emit("update:modelValue", rules.value);
}

function normalizeRules(values: ContractSemanticRuleFormValue[] | undefined) {
  return Array.isArray(values)
    ? values.map((value) => ({
        description: value.description ?? "",
        enabled: value.enabled ?? true,
        jsonTree: value.jsonTree,
        name: value.name ?? "",
        rule: value.rule ?? "",
      }))
    : [];
}

function defaultSemanticRule(): ContractSemanticRuleFormValue {
  return {
    description: "",
    enabled: true,
    jsonTree: JSON.stringify({
      combinator: "and",
      conditions: [defaultCondition()],
      version: 1,
    }),
    name: "",
    rule: "",
  };
}

function defaultCondition(): SemanticCondition {
  return {
    field: "displayName",
    id: createStableId(),
    operator: "select_equals",
    value: "",
  };
}

function ensureRuleIds(length: number) {
  if (ruleIds.value.length === length) {
    return;
  }
  if (ruleIds.value.length > length) {
    ruleIds.value = ruleIds.value.slice(0, length);
    return;
  }
  ruleIds.value = [
    ...ruleIds.value,
    ...Array.from({ length: length - ruleIds.value.length }, createStableId),
  ];
}

function createStableId() {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
}

function conditionsFromRule(rule: ContractSemanticRuleFormValue | undefined): SemanticCondition[] {
  if (rule?.jsonTree) {
    try {
      const parsed = JSON.parse(rule.jsonTree) as {
        conditions?: SemanticCondition[];
        version?: number;
      };
      if (parsed.version === 1 && parsed.conditions?.length) {
        return parsed.conditions.map(normalizeCondition);
      }
    } catch {
      return [defaultCondition()];
    }
  }
  return [defaultCondition()];
}

function normalizeCondition(condition: Partial<SemanticCondition>) {
  const field = fieldConfig(condition.field || "")?.value || "displayName";
  const operator = operatorOptions(field).some((option) => option.value === condition.operator)
    ? condition.operator || defaultOperator(fieldConfig(field)?.type)
    : defaultOperator(fieldConfig(field)?.type);
  return {
    field,
    id: condition.id || defaultCondition().id,
    operator,
    value:
      condition.value === undefined
        ? fieldConfig(field)?.type === "boolean"
          ? true
          : ""
        : condition.value,
  };
}

function buildRule(conditions: SemanticCondition[]) {
  const expressions = conditions.map(conditionExpression).filter(Boolean) as Record<
    string,
    unknown
  >[];
  if (expressions.length === 0) {
    return "";
  }
  return JSON.stringify(expressions.length === 1 ? expressions[0] : { and: expressions });
}

function conditionExpression(condition: SemanticCondition) {
  const field = condition.field;
  const value = normalizedValue(condition);
  const variable = { var: field };
  switch (condition.operator) {
    case "array_contains":
      return containsExpression(variable, arrayValue(condition.value), false);
    case "array_not_contains":
      return containsExpression(variable, arrayValue(condition.value), true);
    case "equal":
    case "select_equals":
      return value === undefined ? undefined : { "==": [variable, value] };
    case "not_equal":
    case "select_not_equals":
      return value === undefined ? undefined : { "!=": [variable, value] };
    case "select_any_in":
      return arrayValue(condition.value).length
        ? { in: [variable, arrayValue(condition.value)] }
        : undefined;
    case "select_not_any_in":
      return arrayValue(condition.value).length
        ? { "!": { in: [variable, arrayValue(condition.value)] } }
        : undefined;
    case "between":
      return rangeExpression(variable, arrayValue(condition.value), false);
    case "not_between":
      return rangeExpression(variable, arrayValue(condition.value), true);
    case "like":
      return value === undefined ? undefined : { in: [value, variable] };
    case "not_like":
      return value === undefined ? undefined : { "!": { in: [value, variable] } };
    case "less":
      return value === undefined ? undefined : { "<": [variable, value] };
    case "less_or_equal":
      return value === undefined ? undefined : { "<=": [variable, value] };
    case "greater":
      return value === undefined ? undefined : { ">": [variable, value] };
    case "greater_or_equal":
      return value === undefined ? undefined : { ">=": [variable, value] };
    case "is_null":
      return { "==": [variable, null] };
    case "is_not_null":
      return { "!=": [variable, null] };
    default:
      return value === undefined ? undefined : { "==": [variable, value] };
  }
}

function normalizedValue(condition: SemanticCondition) {
  if (operatorHasNoValue(condition.operator)) {
    return null;
  }
  const type = fieldConfig(condition.field)?.type;
  if (Array.isArray(condition.value)) {
    const firstValue = condition.value.find((item) => String(item).trim());
    if (firstValue === undefined) {
      return undefined;
    }
    if (type === "number") {
      const numericValue = Number(firstValue);
      return Number.isFinite(numericValue) ? numericValue : undefined;
    }
    if (type === "date") {
      const timestamp = Date.parse(String(firstValue));
      return Number.isFinite(timestamp) ? timestamp : undefined;
    }
    return String(firstValue);
  }
  if (type === "boolean") {
    return condition.value === true || condition.value === "true";
  }
  if (type === "number") {
    const numericValue = Number(condition.value);
    return Number.isFinite(numericValue) ? numericValue : undefined;
  }
  if (type === "date") {
    const timestamp = Date.parse(String(condition.value));
    return Number.isFinite(timestamp) ? timestamp : undefined;
  }
  const value = String(condition.value ?? "").trim();
  return value || undefined;
}

function arrayValue(value: SemanticCondition["value"]) {
  if (Array.isArray(value)) {
    return value.map((item) => String(item).trim()).filter(Boolean);
  }
  return String(value ?? "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function containsExpression(variable: { var: string }, values: string[], negated: boolean) {
  const expressions = values.map((value) =>
    negated ? { "!": { contains: [variable, value] } } : { contains: [variable, value] }
  );
  if (expressions.length === 0) {
    return undefined;
  }
  return expressions.length === 1 ? expressions[0] : { and: expressions };
}

function rangeExpression(variable: { var: string }, values: string[], negated: boolean) {
  const [rawStart, rawEnd] = values;
  if (!rawStart || !rawEnd) {
    return undefined;
  }
  const type = fieldConfig(variable.var)?.type;
  const start = type === "date" ? Date.parse(rawStart) : Number(rawStart);
  const end = type === "date" ? Date.parse(rawEnd) : Number(rawEnd);
  if (!Number.isFinite(start) || !Number.isFinite(end)) {
    return undefined;
  }
  return negated
    ? { or: [{ "<": [variable, start] }, { ">": [variable, end] }] }
    : { and: [{ ">=": [variable, start] }, { "<=": [variable, end] }] };
}

void [
  PlusIcon,
  SquarePenIcon,
  Trash2Icon,
  UniversalSelect,
  Button,
  Input,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Switch,
  Textarea,
  addSemanticRule,
  saveSemanticRule,
  removeSemanticRule,
  addCondition,
  removeCondition,
  updateConditionField,
  canSave,
  valuePlaceholder,
  semanticSelectModel,
  updateConditionValueFromOption,
  semanticOptionsLoading,
  updateRangeCondition,
  rangeValue,
];
</script>
