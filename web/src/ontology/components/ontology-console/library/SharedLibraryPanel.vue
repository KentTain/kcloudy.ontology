<template>
  <div class="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto">
    <div class="flex items-center justify-between gap-3">
      <p class="text-xs text-muted-foreground">
        导入是独立副本，不自动订阅源应用变化；按条目标识幂等导入，不按显示名称合并。
      </p>
      <Button size="sm" variant="outline" :disabled="loading" @click="refresh">
        <RefreshCwIcon class="size-3.5" :class="{ 'animate-spin': loading }" />刷新
      </Button>
    </div>
    <p class="text-sm text-destructive" role="alert" v-if="error">{{ error }}</p>
    <p class="py-4 text-center text-sm text-muted-foreground" role="status" v-else-if="loading">正在加载共享条目…</p>
    <div v-else-if="!entries.length" class="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
      暂无共享发布条目：应用版本发布上线后会在这里出现。
    </div>
    <div v-else class="overflow-x-auto rounded-lg border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead class="w-36">来源应用</TableHead>
            <TableHead class="w-28">发布版本</TableHead>
            <TableHead class="w-24 text-right">三元组数量</TableHead>
            <TableHead>变更说明</TableHead>
            <TableHead class="w-24">引用状态</TableHead>
            <TableHead class="w-28 text-right">操作</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="entry in entries" :key="entry.entryId">
            <TableCell class="font-medium">{{ entry.sourceApplication }}</TableCell>
            <TableCell>{{ entry.version || "未提供" }}</TableCell>
            <TableCell class="text-right tabular-nums">{{ entry.tripleCount }}</TableCell>
            <TableCell class="text-muted-foreground">{{ entry.notes || "未提供" }}</TableCell>
            <TableCell>{{ entry.importedBy.length }} 个应用</TableCell>
            <TableCell class="text-right">
              <Button
                size="sm"
                variant="ghost"
                :disabled="importing === entry.entryId"
                @click="importEntry(entry)"
              >
                {{ importing === entry.entryId ? "导入中…" : "导入到当前应用" }}
              </Button>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </div>
  </div>
</template>
<script lang="ts" setup>
import { RefreshCwIcon } from "lucide-vue-next";
import { ref, watch } from "vue";
import { toast } from "vue-sonner";

import { Button } from "@/components";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  importSharedLibraryEntry,
  listSharedLibraryEntries,
  type SharedLibraryEntry,
} from "@/ontology/api/governance/workspaceSharedLibrary";
import { useOntologyWorkspace } from "@/ontology/components/ontology-console/use-ontology-workspace";

defineOptions({ name: "SharedLibraryPanel" });
const { application } = useOntologyWorkspace();
const entries = ref<SharedLibraryEntry[]>([]);
const loading = ref(false);
const error = ref("");
const importing = ref("");

async function refresh(): Promise<void> {
  if (!application.value) return;
  loading.value = true;
  error.value = "";
  try {
    const response = await listSharedLibraryEntries(application.value);
    entries.value = response.data;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause);
  } finally {
    loading.value = false;
  }
}

async function importEntry(entry: SharedLibraryEntry): Promise<void> {
  importing.value = entry.entryId;
  try {
    const result = await importSharedLibraryEntry(application.value, entry.entryId);
    if (result.imported) {
      toast.success(`已导入 ${result.tripleCount ?? 0} 条三元组到当前应用`);
    } else {
      toast.info("该条目已导入过当前应用（幂等跳过）");
    }
    await refresh();
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : String(cause));
  } finally {
    importing.value = "";
  }
}

watch(application, () => void refresh(), { immediate: true });
</script>
