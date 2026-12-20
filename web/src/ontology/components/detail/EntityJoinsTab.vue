<script setup lang="ts">
/**
 * 连接 tab（table 专属）：payload.joins 展示 + OM PutJoin 增量录入。
 * 读形状（OM TableJoins）：{startDate, dayCount, columnJoins, directTableJoins}，
 * joinCount 为 30 天窗口求和；写面发当日增量对（服务端按列/表对合并 dailyCount）。
 */

import { Plus, Trash2 } from "@lucide/vue";
import { computed, ref } from "vue";

import { Button, Input } from "@/components";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import { putTableJoins } from "@/ontology/api/shared/entityDataPlane";
import type { OmEntityDetail } from "@/ontology/api/shared/entityEngine";

const props = defineProps<{
  collection: string;
  entityType: string;
  entity: OmEntityDetail;
}>();

const emit = defineEmits<{ refresh: [] }>();

interface JoinedWith {
  fullyQualifiedName?: string;
  joinCount?: number;
}
interface ColumnJoin {
  columnName?: string;
  joinedWith?: JoinedWith[];
}

function toLocalDate(date: Date): string {
  const y = date.getFullYear();
  const m = `${date.getMonth() + 1}`.padStart(2, "0");
  const d = `${date.getDate()}`.padStart(2, "0");
  return `${y}-${m}-${d}`;
}

const joins = computed<ColumnJoin[]>(() => {
  const raw = props.entity.joins;
  if (!raw || typeof raw !== "object") return [];
  const tableJoins = raw as {
    columnJoins?: ColumnJoin[];
    directTableJoins?: JoinedWith[];
    joins?: unknown;
  };
  if (Array.isArray(tableJoins.joins)) return tableJoins.joins as ColumnJoin[];
  const columnJoins = tableJoins.columnJoins ?? [];
  const direct = tableJoins.directTableJoins ?? [];
  if (!direct.length) return columnJoins;
  return [...columnJoins, { columnName: "(表级直连)", joinedWith: direct }];
});

const formOpen = ref(false);
const columnName = ref("");
const joinedWithText = ref("");
const saving = ref(false);

async function addJoin() {
  const column = columnName.value.trim();
  const targets = joinedWithText.value
    .split(/[,;\n]/)
    .map((item) => item.trim())
    .filter(Boolean);
  if (!column || !targets.length) {
    notifyError("需提供列名与至少一个对端表路径");
    return;
  }
  saving.value = true;
  try {
    await putTableJoins(props.entity.id, {
      startDate: toLocalDate(new Date()),
      columnJoins: [
        {
          columnName: column,
          joinedWith: targets.map((fqn) => ({ fullyQualifiedName: fqn, joinCount: 1 })),
        },
      ],
    });
    notifySuccess("连接关系已保存");
    formOpen.value = false;
    columnName.value = "";
    joinedWithText.value = "";
    emit("refresh");
  } catch (error) {
    notifyError(getErrorMessage(error, "保存失败"));
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="joins-tab">
    <div class="flex items-center justify-between border-b px-5 py-3">
      <span class="text-sm font-medium">连接关系</span>
      <Button variant="outline" size="sm" data-testid="add-join" @click="formOpen = !formOpen">
        <Plus class="mr-1 h-4 w-4" /> 添加连接
      </Button>
    </div>

    <div v-if="formOpen" class="space-y-3 border-b px-5 py-4" data-testid="join-form">
      <div>
        <label class="mb-1 block text-xs font-medium">列名 *</label>
        <Input v-model="columnName" placeholder="如 user_id" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">对端表路径（逗号/换行分隔）*</label>
        <Input v-model="joinedWithText" placeholder="svc.db.schema.orders" />
      </div>
      <div class="flex justify-end gap-2">
        <Button variant="ghost" size="sm" @click="formOpen = false">取消</Button>
        <Button size="sm" :disabled="saving" data-testid="save-join" @click="addJoin">保存</Button>
      </div>
    </div>

    <ul v-if="joins.length" class="divide-y px-5 py-2" data-testid="joins-list">
      <li v-for="join in joins" :key="join.columnName" class="py-3">
        <p class="text-sm font-medium">{{ join.columnName }}</p>
        <ul class="mt-1 space-y-1">
          <li v-for="(target, index) in join.joinedWith" :key="index" class="flex items-center gap-2 text-sm text-muted-foreground">
            <Trash2 class="h-3 w-3 shrink-0" />
            <span>{{ target.fullyQualifiedName ?? "-" }}</span>
            <span v-if="target.joinCount" class="text-xs">×{{ target.joinCount }}</span>
          </li>
        </ul>
      </li>
    </ul>
    <div v-else class="px-5 py-4 text-sm text-muted-foreground" data-testid="joins-empty">
      暂无连接关系
    </div>
  </div>
</template>
