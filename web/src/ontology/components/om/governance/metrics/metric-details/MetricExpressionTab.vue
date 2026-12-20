<script lang="ts" setup>
import { Loader2Icon, SaveIcon, SquarePenIcon, XIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { CodeMirrorEditor, Select } from "@/components";
import { Button } from "@/components/ui/button";
import { type Metric, type MetricLanguage, metadataClient } from "@/ontology/api/om";
import {
  getMetricLanguageLabel,
  metricLanguageOptions,
} from "@/ontology/components/om/governance/metrics/metric-options";
import { codeMirrorLanguage } from "@/ontology/components/om/governance/metrics/metric-utils";

const props = defineProps<{
  canEdit: boolean;
  metric: Metric;
}>();

const emit = defineEmits<{
  saved: [metric: Metric];
}>();

const editing = ref(false);
const saving = ref(false);
const draftCode = ref("");
const draftLanguage = ref<MetricLanguage>("SQL");

const expression = computed(() => props.metric.metricExpression);
const language = computed(() => expression.value?.language || "SQL");
const languageLabel = computed(() => getMetricLanguageLabel(language.value));
const editorLanguage = computed(() => codeMirrorLanguage(language.value));
const draftEditorLanguage = computed(() => codeMirrorLanguage(draftLanguage.value));
const hasCode = computed(() => Boolean(expression.value?.code?.trim()));

watch(
  () => props.metric.id,
  () => {
    resetDraft();
    editing.value = false;
  }
);

function startEdit() {
  if (!props.canEdit || props.metric.deleted) {
    return;
  }
  resetDraft();
  editing.value = true;
}

function resetDraft() {
  draftCode.value = expression.value?.code ?? "";
  draftLanguage.value = expression.value?.language ?? "SQL";
}

function cancelEdit() {
  resetDraft();
  editing.value = false;
}

async function saveExpression() {
  if (!props.metric.id || saving.value || !props.canEdit || props.metric.deleted) {
    return;
  }

  saving.value = true;
  try {
    const updated = await metadataClient.api.metrics.updateMetric(props.metric, {
      metricExpression: {
        code: draftCode.value.trim() || undefined,
        language: draftLanguage.value,
      },
    });
    emit("saved", updated);
    editing.value = false;
    toast.success("表达式已保存");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "表达式保存失败");
  } finally {
    saving.value = false;
  }
}

function updateLanguage(value: string | number | null) {
  draftLanguage.value = (value || "SQL") as MetricLanguage;
}
</script>

<template>
  <section class="pb-4">
    <div class="overflow-hidden rounded-lg border bg-background">
      <div class="flex flex-wrap items-center justify-between gap-3 border-b bg-muted/60 px-4 py-3" :class="editing ? 'border-none pb-0' : ''">
        <div class="min-w-0">
          <h2 class="text-sm font-medium">{{ editing ? "编辑表达式" : languageLabel }}</h2>
          <p class="mt-0.5 text-xs text-muted-foreground">指标表达式类型与计算代码</p>
        </div>
        <div class="flex items-center gap-2">
          <template v-if="editing">
            <Button size="sm" type="button" variant="outline" :disabled="saving" @click="cancelEdit">
              <XIcon class="size-4" />
              取消
            </Button>
            <Button size="sm" type="button" :disabled="saving" @click="saveExpression">
              <Loader2Icon class="size-4 animate-spin" v-if="saving" />
              <SaveIcon class="size-4" v-else />
              保存
            </Button>
          </template>
          <Button size="sm" type="button" variant="outline" v-else :disabled="!canEdit || metric.deleted" @click="startEdit">
            <SquarePenIcon class="size-4" />
            编辑
          </Button>
        </div>
      </div>

      <div class="grid">
        <template v-if="editing">
          <label class="flex items-center gap-2 text-sm border-b bg-muted/60 py-3 px-4">
            <span class="font-medium">语言</span>
            <Select
              placeholder="请选择表达式语言"
              trigger-class="w-80 bg-white"
              :disabled="saving"
              :model-value="draftLanguage"
              :options="metricLanguageOptions"
              :searchable="false"
              @update:model-value="updateLanguage" />
          </label>
          <CodeMirrorEditor
            class="border-none rounded-none"
            height="420px"
            placeholder="输入指标计算表达式，默认使用 SQL"
            v-model="draftCode"
            :disabled="saving"
            :language="draftEditorLanguage" />
        </template>

        <template v-else>
          <CodeMirrorEditor
            class="border-none rounded-none"
            height="420px"
            mode="readonly"
            readonly
            v-if="hasCode"
            :language="editorLanguage"
            :model-value="expression?.code" />
          <div class="flex min-h-60 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else>
            <div class="grid gap-1">
              <h3 class="text-sm font-semibold">暂无表达式</h3>
              <p class="text-sm text-muted-foreground">当前指标没有配置计算表达式。</p>
            </div>
          </div>
        </template>
      </div>
    </div>
  </section>
</template>
