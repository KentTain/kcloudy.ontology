<script setup lang="ts">
/**
 * 自定义属性 tab（横切）：payload 顶层键值读写，走实体 PATCH 通道
 * （D1 裁决零后端：add/remove 语义 + 版本随写递增）。保存后抛 refreshed
 * 由详情页重取实体；系统结构键（核心列/关系/数据面 section）不视为自定义属性。
 *
 * C10 余项 B3（组 4）：传入 entityType 时拉取 /types 定义，命中定义的键按
 * propertyType 渲染结构化控件（markdown→Textarea/boolean→Switch/enum→Select/
 * date→DateInput/int→数字 Input），编辑值走 replace op（后端按定义校验值形态）；
 * 未命中定义的键保持自由键值行（JSON 解析，C2 向后兼容）。
 */
import { Plus, Trash2 } from "@lucide/vue";
import { computed, onMounted, ref } from "vue";

import { Badge, Button, DateInput, Input, Select, Switch, Textarea } from "@/components";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  type CustomPropertyDefinition,
  listCustomPropertyDefinitions,
} from "@/ontology/api/governance/customProperties";
import { patchEntityByName } from "@/ontology/api/shared/entityEngine";

/** 系统结构键：核心列/OM 基础字段/关系字段/数据面 payload section */
const CORE_PAYLOAD_KEYS = new Set([
  "id",
  "name",
  "displayName",
  "fullyQualifiedName",
  "description",
  "version",
  "deleted",
  "updatedAt",
  "updatedBy",
  "changedBy",
  "changeDescription",
  "incrementalChangeDescription",
  "owner",
  "tags",
  "service",
  "serviceType",
  "domains",
  "parent",
  "extension",
  "columns",
  "dataModel",
  "pipelineObservability",
  "tableProfilerConfig",
  "databaseSchemaProfilerConfig",
  "joins",
  "customMetrics",
  "sampleData",
  "tableQueries",
  "testSuite",
  "entityLink",
  "parameterValues",
  "testDefinition",
]);

const props = defineProps<{
  collection: string;
  fqn: string;
  entity: Record<string, unknown>;
  canEdit: boolean;
  /** 实体类型（C10 余项 B3）：传入才拉取强类型定义 */
  entityType?: string;
}>();

const emit = defineEmits<{ refreshed: [] }>();

interface CustomEntry {
  key: string;
  value: unknown;
}

const entries = computed<CustomEntry[]>(() =>
  Object.entries(props.entity)
    .filter(([key]) => !CORE_PAYLOAD_KEYS.has(key))
    .filter(([, value]) => value !== undefined && value !== null)
    .map(([key, value]) => ({ key, value }))
    .sort((a, b) => a.key.localeCompare(b.key))
);

// ========== 强类型定义（C10 余项 B3） ==========

const definitions = ref<CustomPropertyDefinition[]>([]);
const definitionsByName = computed(
  () => new Map(definitions.value.map((definition) => [definition.name, definition]))
);

async function loadDefinitions() {
  if (!props.entityType) return;
  try {
    definitions.value = await listCustomPropertyDefinitions(props.entityType);
  } catch {
    definitions.value = []; // 定义面不可用不阻塞自由键值读写
  }
}

onMounted(loadDefinitions);

/** 键命中的定义控件型；未命中返回 null（自由键值） */
function controlFor(key: string): string | null {
  const definition = definitionsByName.value.get(key);
  return definition?.propertyType?.name ?? null;
}

function enumOptions(key: string): { label: string; value: string }[] {
  const definition = definitionsByName.value.get(key);
  return (definition?.propertyType?.config?.options ?? []).map((value) => ({
    label: value,
    value,
  }));
}

// ========== 编辑态（命中定义键的 replace 编辑） ==========

const edits = ref<Record<string, unknown>>({});

function setEdit(key: string, value: unknown) {
  edits.value = { ...edits.value, [key]: value };
}

/** 文本类控件的当前值（编辑值优先，回退实体现值） */
function editText(key: string, current: unknown): string {
  const value = key in edits.value ? edits.value[key] : current;
  return value === null || value === undefined ? "" : String(value);
}

/** Switch 的当前布尔值 */
function editBool(key: string, current: unknown): boolean {
  const value = key in edits.value ? edits.value[key] : current;
  return value === true;
}

const newKey = ref("");
const newValue = ref("");
/** 新增行命中定义时的类型控件值（enum/date 选值、boolean、number 字符串） */
const newTypedValue = ref<unknown>(undefined);
const saving = ref(false);
const removedKeys = ref<string[]>([]);
const errorMessage = ref("");

const newControl = computed(() => (newKey.value.trim() ? controlFor(newKey.value.trim()) : null));

function displayValue(value: unknown): string {
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

/** 值解析：结构化 JSON 字面量尝试解析，否则存原始字符串（D1 类型系统简化） */
function parseValue(raw: string): unknown {
  const trimmed = raw.trim();
  if (/^[[{"\d-]/.test(trimmed) || ["true", "false", "null"].includes(trimmed)) {
    try {
      return JSON.parse(trimmed);
    } catch {
      return raw;
    }
  }
  return raw;
}

function toggleRemove(key: string) {
  if (removedKeys.value.includes(key)) {
    removedKeys.value = removedKeys.value.filter((item) => item !== key);
  } else {
    removedKeys.value = [...removedKeys.value, key];
  }
}

/** 新增行取值：命中定义按型，未命中走 JSON 解析 */
function newValueFor(control: string | null): unknown {
  if (control === "int") return Number(newValue.value);
  if (control === "boolean") return newTypedValue.value === true;
  if (control === "enum" || control === "date") return newTypedValue.value;
  if (control === "markdown" || control === "string") return newValue.value;
  return parseValue(newValue.value);
}

async function saveAll() {
  const operations: { op: "add" | "remove" | "replace"; path: string; value?: unknown }[] = [];
  const pendingKey = newKey.value.trim();
  if (pendingKey) {
    if (
      entries.value.some((entry) => entry.key === pendingKey) ||
      removedKeys.value.includes(pendingKey)
    ) {
      errorMessage.value = `自定义属性键已存在: ${pendingKey}`;
      return;
    }
    if (pendingKey.includes("/")) {
      errorMessage.value = "键名不能包含 '/'";
      return;
    }
    operations.push({
      op: "add",
      path: `/${pendingKey}`,
      value: newValueFor(newControl.value),
    });
  }
  for (const [key, value] of Object.entries(edits.value)) {
    operations.push({ op: "replace", path: `/${key}`, value });
  }
  for (const key of removedKeys.value) {
    operations.push({ op: "remove", path: `/${key}` });
  }
  if (!operations.length) {
    errorMessage.value = "请先新增键值或标记删除";
    return;
  }
  saving.value = true;
  errorMessage.value = "";
  try {
    await patchEntityByName(props.collection, props.fqn, operations);
    notifySuccess("自定义属性已保存");
    newKey.value = "";
    newValue.value = "";
    newTypedValue.value = undefined;
    edits.value = {};
    removedKeys.value = [];
    emit("refreshed");
  } catch (error) {
    notifyError(getErrorMessage(error, "自定义属性保存失败"));
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="custom-properties-tab">
    <div class="flex items-center justify-between border-b px-5 py-3 text-sm font-medium">
      <span>自定义属性</span>
      <span class="text-xs font-normal text-muted-foreground">保存后实体版本递增</span>
    </div>

    <div class="px-5 py-4">
      <!-- 空态 -->
      <p
        v-if="!entries.length && canEdit"
        class="text-sm text-muted-foreground"
        data-testid="custom-properties-empty"
      >
        暂无自定义属性，可在下方新增键值
      </p>
      <p v-else-if="!entries.length" class="text-sm text-muted-foreground" data-testid="custom-properties-empty">
        暂无自定义属性
      </p>

      <!-- 键值列表 -->
      <ul v-else class="divide-y text-sm" data-testid="custom-properties-list">
        <li
          v-for="entry in entries"
          :key="entry.key"
          class="flex items-start justify-between gap-4 py-2"
          :data-testid="`custom-property-row-${entry.key}`"
        >
          <!-- 命中定义：结构化编辑控件（replace 语义，后端按定义校验值形态） -->
          <div
            v-if="canEdit && controlFor(entry.key)"
            class="min-w-0 flex-1"
            :data-testid="`custom-property-edit-${entry.key}`"
          >
            <p class="mb-1 flex items-center gap-2 font-medium">
              {{ entry.key }}
              <Badge variant="secondary" class="h-5 px-1.5 text-xs">{{ controlFor(entry.key) }}</Badge>
            </p>
            <Input
              v-if="controlFor(entry.key) === 'int'"
              :model-value="editText(entry.key, entry.value)"
              type="number"
              class="max-w-48"
              @update:model-value="(value: string | number | null) => setEdit(entry.key, Number(value))"
            />
            <div v-else-if="controlFor(entry.key) === 'boolean'">
              <Switch
                :model-value="editBool(entry.key, entry.value)"
                @update:model-value="(value: boolean) => setEdit(entry.key, value)"
              />
            </div>
            <Select
              v-else-if="controlFor(entry.key) === 'enum'"
              :options="enumOptions(entry.key)"
              :model-value="editText(entry.key, entry.value) || undefined"
              class="max-w-48"
              @update:model-value="(value) => setEdit(entry.key, value)"
            />
            <DateInput
              v-else-if="controlFor(entry.key) === 'date'"
              :model-value="editText(entry.key, entry.value)"
              class="max-w-48"
              @update:model-value="(value) => setEdit(entry.key, value)"
            />
            <Textarea
              v-else-if="controlFor(entry.key) === 'markdown'"
              :model-value="editText(entry.key, entry.value)"
              class="min-h-16"
              @update:model-value="(value) => setEdit(entry.key, value)"
            />
            <Input
              v-else
              :model-value="editText(entry.key, entry.value)"
              class="max-w-64"
              @update:model-value="(value) => setEdit(entry.key, value)"
            />
          </div>
          <!-- 未命中定义：只读展示（自由键值，保持 C2 行为） -->
          <div v-else class="min-w-0 flex-1" :class="{ 'opacity-50 line-through': removedKeys.includes(entry.key) }">
            <p class="font-medium">{{ entry.key }}</p>
            <p class="break-all whitespace-pre-wrap text-muted-foreground">{{ displayValue(entry.value) }}</p>
          </div>
          <Button
            v-if="canEdit"
            variant="ghost"
            size="sm"
            class="shrink-0"
            :class="removedKeys.includes(entry.key) ? 'text-foreground' : 'text-destructive'"
            :data-testid="`custom-property-remove-${entry.key}`"
            @click="toggleRemove(entry.key)"
          >
            <Trash2 class="h-4 w-4" />
          </Button>
        </li>
      </ul>

      <!-- 新增行 -->
      <div v-if="canEdit" class="mt-4 space-y-2 border-t pt-4">
        <div class="flex items-center gap-2">
          <Input
            v-model="newKey"
            class="w-56"
            placeholder="属性键（如 businessOwner）"
            data-testid="custom-property-key-input"
          />
          <span class="text-xs text-muted-foreground">
            {{ newControl ? `命中定义（${newControl}），按类型录入` : "值可为文本或 JSON" }}
          </span>
        </div>
        <!-- 命中定义：类型控件 -->
        <div v-if="newControl === 'int'" data-testid="custom-property-new-typed">
          <Input v-model="newValue" type="number" placeholder="数值" />
        </div>
        <div v-else-if="newControl === 'boolean'" data-testid="custom-property-new-typed">
          <Switch :model-value="newTypedValue === true" @update:model-value="(value: boolean) => (newTypedValue = value)" />
        </div>
        <div v-else-if="newControl === 'enum'" data-testid="custom-property-new-typed">
          <Select
            :options="newKey.trim() ? enumOptions(newKey.trim()) : []"
            :model-value="(newTypedValue as string) || undefined"
            class="max-w-48"
            @update:model-value="(value) => (newTypedValue = value)"
          />
        </div>
        <div v-else-if="newControl === 'date'" data-testid="custom-property-new-typed">
          <DateInput
            :model-value="(newTypedValue as string) ?? ''"
            class="max-w-48"
            @update:model-value="(value) => (newTypedValue = value)"
          />
        </div>
        <Textarea
          v-else
          v-model="newValue"
          class="min-h-16"
          placeholder="属性值"
          data-testid="custom-property-value-input"
        />
        <div class="flex items-center gap-2">
          <Button size="sm" :disabled="saving" data-testid="custom-property-save" @click="saveAll">
            <Plus class="mr-1 h-4 w-4" /> 保存
          </Button>
          <span v-if="errorMessage" class="text-xs text-destructive" data-testid="custom-property-error">
            {{ errorMessage }}
          </span>
        </div>
      </div>
    </div>
  </div>
</template>
