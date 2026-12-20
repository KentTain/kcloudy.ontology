<script setup lang="ts">
/**
 * 查询 tab（分析类资产）：列出查询资产 + 新建查询（D12：name/SQL 提交，
 * 成功刷新并可跳 QueryView）+ usageOf 边关联/取消关联 + 全屏视图跳转。
 */

import { Link2, Link2Off, Maximize2, Plus } from "@lucide/vue";
import { onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";

import { Button, Input, Loading } from "@/components";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  addQueryUsage,
  createQuery,
  listQueries,
  type QueryAsset,
  removeQueryUsage,
} from "@/ontology/api/shared/entityDataPlane";
import type { OmEntityDetail } from "@/ontology/api/shared/entityEngine";

const props = defineProps<{
  collection: string;
  entityType: string;
  entity: OmEntityDetail;
}>();

const router = useRouter();
const loading = ref(false);
const queries = ref<QueryAsset[]>([]);

const ENTITY_TYPE_REFS: Record<string, string> = {
  table: "table",
  dashboard: "dashboard",
  dashboardDataModel: "dashboardDataModel",
};

// ========== 新建查询（D12） ==========

const formOpen = ref(false);
const creating = ref(false);
const formError = ref("");
const createForm = reactive({ name: "", sql: "" });

async function submitQuery() {
  const sql = createForm.sql.trim();
  if (!sql) {
    formError.value = "SQL 为必填";
    return;
  }
  creating.value = true;
  formError.value = "";
  try {
    const created = await createQuery({
      name: createForm.name.trim() || undefined,
      query: sql,
    });
    notifySuccess("查询已创建");
    formOpen.value = false;
    createForm.name = "";
    createForm.sql = "";
    await loadQueries();
    const createdFqn = created.fullyQualifiedName;
    if (createdFqn) {
      void router.push(`/ontology/queries/${encodeURIComponent(createdFqn)}/view`);
    }
  } catch (error) {
    formError.value = getErrorMessage(error, "创建失败");
  } finally {
    creating.value = false;
  }
}

async function loadQueries() {
  loading.value = true;
  try {
    queries.value = await listQueries(50);
  } catch (error) {
    notifyError(getErrorMessage(error, "查询列表加载失败"));
  } finally {
    loading.value = false;
  }
}

onMounted(loadQueries);

function sqlSnippet(sql: string | undefined): string {
  if (!sql) return "-";
  return sql.length > 120 ? `${sql.slice(0, 120)}…` : sql;
}

function openFullScreen(query: QueryAsset) {
  router.push(`/ontology/queries/${encodeURIComponent(query.fullyQualifiedName)}/view`);
}

async function associate(query: QueryAsset) {
  try {
    await addQueryUsage(query.id, [
      {
        id: props.entity.id,
        type: ENTITY_TYPE_REFS[props.entityType],
        fullyQualifiedName: props.entity.fullyQualifiedName,
      },
    ]);
    notifySuccess(`已关联查询: ${query.displayName || query.name}`);
  } catch (error) {
    notifyError(getErrorMessage(error, "关联失败"));
  }
}

async function disassociate(query: QueryAsset) {
  try {
    await removeQueryUsage(query.id, [
      {
        id: props.entity.id,
        type: ENTITY_TYPE_REFS[props.entityType],
        fullyQualifiedName: props.entity.fullyQualifiedName,
      },
    ]);
    notifySuccess(`已取消关联: ${query.displayName || query.name}`);
  } catch (error) {
    notifyError(getErrorMessage(error, "取消关联失败"));
  }
}
</script>

<template>
  <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="queries-tab">
    <div class="flex items-center justify-between border-b px-5 py-3">
      <span class="text-sm font-medium">查询</span>
      <Button
        size="sm"
        data-testid="create-query-button"
        @click="formOpen = !formOpen; formError = ''"
      >
        <Plus class="mr-1 h-4 w-4" /> 新建查询
      </Button>
    </div>
    <div v-if="formOpen" class="space-y-2 border-b bg-muted/20 px-5 py-3" data-testid="create-query-form">
      <Input
        v-model="createForm.name"
        placeholder="查询名称（可选，缺省由 SQL 派生）"
        data-testid="create-query-name"
      />
      <textarea
        v-model="createForm.sql"
        class="h-28 w-full rounded-md border bg-transparent px-3 py-2 font-mono text-xs"
        placeholder="SELECT ..."
        data-testid="create-query-sql"
      />
      <p v-if="formError" class="text-xs text-destructive" data-testid="create-query-error">
        {{ formError }}
      </p>
      <Button
        size="sm"
        :disabled="creating"
        data-testid="create-query-submit"
        @click="submitQuery"
      >
        创建
      </Button>
    </div>
    <div v-if="loading" class="px-5 py-4"><Loading /></div>
    <ul v-else-if="queries.length" class="divide-y px-5 py-2">
      <li v-for="query in queries" :key="query.id" class="flex flex-col gap-1.5 py-3">
        <div class="flex items-center justify-between gap-2">
          <span class="text-sm font-medium">{{ query.displayName || query.name }}</span>
          <div class="flex items-center gap-1">
            <Button
              variant="ghost"
              size="sm"
              :data-testid="`associate-query-${query.id}`"
              @click="associate(query)"
            >
              <Link2 class="mr-1 h-4 w-4" /> 关联到当前资产
            </Button>
            <Button
              variant="ghost"
              size="sm"
              :data-testid="`disassociate-query-${query.id}`"
              @click="disassociate(query)"
            >
              <Link2Off class="mr-1 h-4 w-4" /> 取消关联
            </Button>
            <Button
              variant="outline"
              size="sm"
              :data-testid="`fullscreen-query-${query.id}`"
              @click="openFullScreen(query)"
            >
              <Maximize2 class="mr-1 h-4 w-4" /> 全屏视图
            </Button>
          </div>
        </div>
        <pre class="overflow-auto rounded-lg bg-muted/40 p-2 text-xs text-muted-foreground">{{ sqlSnippet(query.query) }}</pre>
      </li>
    </ul>
    <div v-else class="px-5 py-4 text-sm text-muted-foreground" data-testid="queries-empty">
      暂无查询记录
    </div>
  </div>
</template>
