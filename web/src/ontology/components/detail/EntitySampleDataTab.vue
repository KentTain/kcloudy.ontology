<script setup lang="ts">
/**
 * 样本数据 tab（table/topic/container/searchIndex）：
 * om_sample_data 整体替换语义；按 OM 形态 {columns, rows} 展示，
 * 非该形态回退 JSON 展示。编辑以 JSON 文本录入。
 */

import { onMounted, ref } from "vue";

import { Button, Loading, Textarea } from "@/components";
import {
  confirmAction,
  getErrorMessage,
  notifyError,
  notifySuccess,
} from "@/framework/utils/feedback";
import {
  deleteSampleData,
  getSampleData,
  putSampleData,
} from "@/ontology/api/shared/entityDataPlane";
import type { OmEntityDetail } from "@/ontology/api/shared/entityEngine";

const props = defineProps<{
  collection: string;
  entityType: string;
  entity: OmEntityDetail;
}>();

const loading = ref(false);
const rows = ref<Record<string, unknown> | null>(null);
const editorOpen = ref(false);
const editorText = ref("");
const saving = ref(false);

/** OM 形态：{columns: string[], rows: unknown[][]} */
const tableShape = ref<{ columns: string[]; rows: unknown[][] } | null>(null);

async function loadSampleData() {
  loading.value = true;
  try {
    const data = await getSampleData(props.collection, props.entity.id);
    rows.value = data;
    const columns = data?.columns;
    if (Array.isArray(columns) && Array.isArray(data?.rows)) {
      tableShape.value = {
        columns: columns.map(String),
        rows: data.rows as unknown[][],
      };
    } else {
      tableShape.value = null;
    }
  } catch (error) {
    notifyError(getErrorMessage(error, "样本数据加载失败"));
  } finally {
    loading.value = false;
  }
}

onMounted(loadSampleData);

function openEditor() {
  editorText.value = rows.value
    ? JSON.stringify(rows.value, null, 2)
    : '{\n  "columns": [],\n  "rows": []\n}';
  editorOpen.value = true;
}

async function saveSampleData() {
  let parsed: unknown;
  try {
    parsed = JSON.parse(editorText.value);
  } catch {
    notifyError("样本数据必须是合法 JSON");
    return;
  }
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
    notifyError("样本数据必须是 JSON 对象（如 {columns, rows}）");
    return;
  }
  saving.value = true;
  try {
    await putSampleData(props.collection, props.entity.id, parsed as Record<string, unknown>);
    notifySuccess("样本数据已保存");
    editorOpen.value = false;
    await loadSampleData();
  } catch (error) {
    notifyError(getErrorMessage(error, "保存失败"));
  } finally {
    saving.value = false;
  }
}

async function removeSampleData() {
  if (
    !(await confirmAction({ title: "删除样本数据", description: "确定删除该实体的样本数据？" }))
  ) {
    return;
  }
  try {
    await deleteSampleData(props.collection, props.entity.id);
    notifySuccess("样本数据已删除");
    await loadSampleData();
  } catch (error) {
    notifyError(getErrorMessage(error, "删除失败"));
  }
}
</script>

<template>
  <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="sample-data-tab">
    <div class="flex items-center justify-between border-b px-5 py-3">
      <span class="text-sm font-medium">样本数据</span>
      <div class="flex items-center gap-2">
        <Button variant="outline" size="sm" data-testid="edit-sample-data" @click="openEditor">
          {{ rows ? "编辑" : "录入样本" }}
        </Button>
        <Button
          v-if="rows"
          variant="ghost"
          size="sm"
          class="text-destructive"
          data-testid="delete-sample-data"
          @click="removeSampleData"
        >
          删除
        </Button>
      </div>
    </div>

    <div v-if="loading" class="px-5 py-4"><Loading /></div>
    <div v-else-if="tableShape" class="overflow-auto px-5 py-4" data-testid="sample-data-table">
      <table class="w-full text-sm">
        <thead>
          <tr class="border-b text-left text-muted-foreground">
            <th v-for="column in tableShape.columns" :key="column" class="px-2 py-1.5 font-medium">
              {{ column }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, index) in tableShape.rows" :key="index" class="border-b last:border-0">
            <td v-for="(cell, cellIndex) in row" :key="cellIndex" class="px-2 py-1.5">
              {{ cell ?? "-" }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-else-if="rows" class="px-5 py-4" data-testid="sample-data-json">
      <pre class="overflow-auto rounded-lg bg-muted/40 p-3 text-xs">{{ JSON.stringify(rows, null, 2) }}</pre>
    </div>
    <div v-else class="px-5 py-4 text-sm text-muted-foreground" data-testid="sample-data-empty">
      暂无样本数据
    </div>

    <div v-if="editorOpen" class="border-t px-5 py-4" data-testid="sample-data-editor">
      <Textarea v-model="editorText" class="min-h-[200px] font-mono text-xs" />
      <div class="mt-2 flex justify-end gap-2">
        <Button variant="ghost" size="sm" @click="editorOpen = false">取消</Button>
        <Button size="sm" :disabled="saving" data-testid="save-sample-data" @click="saveSampleData">
          保存
        </Button>
      </div>
    </div>
  </div>
</template>
