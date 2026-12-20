<script setup lang="ts">
/**
 * Profiler 配置结构化弹窗（C10 余项 B4，组 5）：
 * enabled 开关 / profileSample 抽样比 / excludeColumns·includeColumns 列勾选（列清单由
 * 挂载方从实体 payload.columns 传入）；「源码」折叠区保留 JSON 直编——提交时以解析后的
 * 源码对象为基底，结构化字段覆盖合并（未知键保留），profileSample 留空则移除该键。
 */

import { ref, watch } from "vue";

import { Button, Checkbox, Input, Modal, Switch, Textarea } from "@/components";

interface Props {
  open: boolean;
  config: Record<string, unknown> | null;
  columns?: string[];
}

const props = withDefaults(defineProps<Props>(), {
  columns: () => [],
});

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [body: Record<string, unknown>];
}>();

const enabled = ref(true);
const profileSample = ref("");
const excluded = ref<string[]>([]);
const included = ref<string[]>([]);
const sourceText = ref("");
const showSource = ref(false);
const sourceError = ref("");

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    const base = props.config ?? {};
    enabled.value = base.enabled === undefined ? true : Boolean(base.enabled);
    profileSample.value = typeof base.profileSample === "number" ? String(base.profileSample) : "";
    excluded.value = Array.isArray(base.excludeColumns) ? base.excludeColumns.map(String) : [];
    included.value = Array.isArray(base.includeColumns) ? base.includeColumns.map(String) : [];
    sourceText.value = JSON.stringify(base, null, 2);
    showSource.value = false;
    sourceError.value = "";
  },
  // 初始即以 open=true 挂载时也需回填
  { immediate: true }
);

function toggle(list: string[], name: string) {
  const index = list.indexOf(name);
  if (index >= 0) list.splice(index, 1);
  else list.push(name);
}

function buildBody(): Record<string, unknown> | null {
  let body: Record<string, unknown> = {};
  const text = sourceText.value.trim();
  if (text) {
    try {
      body = JSON.parse(text) as Record<string, unknown>;
    } catch {
      sourceError.value = "源码必须是合法 JSON 对象";
      return null;
    }
  }
  body.enabled = enabled.value;
  const sample = Number(profileSample.value);
  if (profileSample.value.trim() !== "" && Number.isFinite(sample)) {
    body.profileSample = sample;
  } else {
    delete body.profileSample;
  }
  body.excludeColumns = [...excluded.value];
  body.includeColumns = [...included.value];
  return body;
}

function submit() {
  sourceError.value = "";
  const body = buildBody();
  if (body === null) return;
  emit("saved", body);
}
</script>

<template>
  <Modal
    :model-value="open"
    title="Profiler 配置"
    data-testid="profiler-config-dialog"
    @update:model-value="emit('update:open', $event)"
  >
    <div class="flex flex-col gap-4">
      <div class="flex items-center justify-between gap-3">
        <div>
          <p class="text-sm font-medium">启用画像</p>
          <p class="text-xs text-muted-foreground">关闭后周期任务跳过该表</p>
        </div>
        <div data-testid="config-enabled">
          <Switch :model-value="enabled" @update:model-value="enabled = Boolean($event)" />
        </div>
      </div>
      <div>
        <p class="mb-1 text-sm font-medium">抽样比 profileSample（%，留空为全量）</p>
        <Input
          v-model="profileSample"
          type="number"
          placeholder="如 75"
          data-testid="config-profile-sample"
        />
      </div>
      <div class="grid gap-4 md:grid-cols-2">
        <div>
          <p class="mb-1 text-sm font-medium">排除列 excludeColumns</p>
          <div class="max-h-40 overflow-auto rounded-lg border p-2">
            <label
              v-for="name in columns"
              :key="`exclude-${name}`"
              class="flex items-center gap-2 py-1 text-sm"
              :data-testid="`config-column-exclude-${name}`"
            >
              <Checkbox
                :model-value="excluded.includes(name)"
                @update:model-value="toggle(excluded, name)"
              />
              <span class="font-mono text-xs">{{ name }}</span>
            </label>
            <p v-if="!columns.length" class="py-2 text-xs text-muted-foreground">无列清单</p>
          </div>
        </div>
        <div>
          <p class="mb-1 text-sm font-medium">包含列 includeColumns</p>
          <div class="max-h-40 overflow-auto rounded-lg border p-2">
            <label
              v-for="name in columns"
              :key="`include-${name}`"
              class="flex items-center gap-2 py-1 text-sm"
              :data-testid="`config-column-include-${name}`"
            >
              <Checkbox
                :model-value="included.includes(name)"
                @update:model-value="toggle(included, name)"
              />
              <span class="font-mono text-xs">{{ name }}</span>
            </label>
            <p v-if="!columns.length" class="py-2 text-xs text-muted-foreground">无列清单</p>
          </div>
        </div>
      </div>
      <div class="rounded-lg border">
        <button
          type="button"
          class="flex w-full items-center justify-between px-3 py-2 text-sm font-medium"
          data-testid="config-source-toggle"
          @click="showSource = !showSource"
        >
          源码（JSON）
          <span class="text-xs text-muted-foreground">{{ showSource ? "收起" : "展开" }}</span>
        </button>
        <div v-if="showSource" class="border-t px-3 py-2">
          <Textarea
            v-model="sourceText"
            class="min-h-[120px] font-mono text-xs"
            data-testid="config-source-text"
          />
          <p v-if="sourceError" class="mt-1 text-xs text-destructive" data-testid="config-source-error">
            {{ sourceError }}
          </p>
        </div>
      </div>
    </div>
    <template #footer>
      <Button variant="outline" @click="emit('update:open', false)">取消</Button>
      <Button data-testid="config-save" @click="submit">保存</Button>
    </template>
  </Modal>
</template>
