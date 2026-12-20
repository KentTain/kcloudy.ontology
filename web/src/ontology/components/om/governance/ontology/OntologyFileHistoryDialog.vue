<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-2xl">
      <DialogHeader>
        <DialogTitle>版本历史</DialogTitle>
        <DialogDescription>
          {{ artifact?.name || artifact?.id }} 的历史版本快照（更新时自动留存，不可变）。
        </DialogDescription>
      </DialogHeader>

      <div class="rounded-md border">
        <Table data-testid="artifact-history-table">
          <TableHeader>
            <TableRow>
              <TableHead class="w-16 text-right">版本</TableHead>
              <TableHead class="w-24">格式</TableHead>
              <TableHead>保存时间</TableHead>
              <TableHead class="w-28 text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-if="versions.length === 0">
              <TableCell colspan="4" class="h-16 text-center text-muted-foreground">
                {{ loading ? "加载中..." : "暂无历史版本" }}
              </TableCell>
            </TableRow>
            <TableRow v-for="item in versions" :key="item.version">
              <TableCell class="text-right font-medium">v{{ item.version }}</TableCell>
              <TableCell class="text-muted-foreground">{{ item.format }}</TableCell>
              <TableCell class="text-muted-foreground">
                {{ formatDateTime(item.updatedAt ?? undefined) }}
              </TableCell>
              <TableCell class="text-right">
                <Button variant="ghost" size="sm" :disabled="loading" @click="viewVersion(item)">
                  查看
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  :disabled="loading"
                  @click="downloadVersion(item)">
                  下载
                </Button>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>

      <div v-if="viewing" class="grid gap-2">
        <div class="flex items-center justify-between">
          <p class="text-sm font-medium">v{{ viewing.version }} 内容（{{ viewing.format }}）</p>
          <Button variant="ghost" size="sm" @click="viewing = null">收起</Button>
        </div>
        <pre
          class="max-h-64 overflow-auto rounded-md bg-muted p-3 font-mono text-xs"
          data-testid="artifact-version-content">{{ viewing.content }}</pre>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="close">关闭</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { ref } from "vue";
import { toast } from "vue-sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  downloadWorkspaceArtifact,
  getWorkspaceArtifactVersion,
  listWorkspaceArtifactHistory,
  saveArtifactDownload,
  type WorkspaceArtifact,
  type WorkspaceArtifactVersion,
} from "@/ontology/api/governance/workspaceArtifacts";
import { formatDateTime } from "@/ontology/components/om/common/member-options";

defineOptions({ name: "OntologyFileHistoryDialog" });

const open = ref(false);
const loading = ref(false);
const artifact = ref<WorkspaceArtifact | null>(null);
const versions = ref<WorkspaceArtifactVersion[]>([]);
const viewing = ref<WorkspaceArtifactVersion | null>(null);

async function openDialog(target: WorkspaceArtifact) {
  artifact.value = target;
  viewing.value = null;
  open.value = true;
  await loadHistory();
}

async function loadHistory() {
  if (!artifact.value) {
    return;
  }
  loading.value = true;
  try {
    versions.value = await listWorkspaceArtifactHistory(artifact.value.id);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "版本历史加载失败");
  } finally {
    loading.value = false;
  }
}

async function viewVersion(target: WorkspaceArtifactVersion) {
  if (!artifact.value) {
    return;
  }
  loading.value = true;
  try {
    viewing.value = await getWorkspaceArtifactVersion(artifact.value.id, target.version);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "版本内容加载失败");
  } finally {
    loading.value = false;
  }
}

async function downloadVersion(target: WorkspaceArtifactVersion) {
  if (!artifact.value) {
    return;
  }
  try {
    saveArtifactDownload(await downloadWorkspaceArtifact(artifact.value.id, target.version));
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "下载失败");
  }
}

function close() {
  open.value = false;
}

function handleOpenChange(value: boolean) {
  if (!value) {
    close();
  }
}

defineExpose({ openDialog });
</script>
