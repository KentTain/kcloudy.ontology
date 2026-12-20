<template>
  <div class="flex h-full min-h-0 flex-col gap-4 overflow-y-auto">
    <section class="flex flex-col gap-2">
      <div class="flex items-center justify-between gap-2">
        <div>
          <h2 class="text-sm font-semibold">本体文件</h2>
          <p class="text-xs text-muted-foreground">
            上传 .ttl / .rdf / .jsonld / .nt 本体文件：原文入库、服务端解析入内容图、自动留存版本历史。
          </p>
        </div>
        <Button v-if="canWrite" size="sm" data-testid="artifact-create" @click="openCreate">
          <PlusIcon class="size-4" />
          上传本体文件
        </Button>
      </div>
      <div class="rounded-md border">
        <Table data-testid="artifact-table">
          <TableHeader>
            <TableRow>
              <TableHead class="w-44">名称</TableHead>
              <TableHead class="w-28">工件类型</TableHead>
              <TableHead class="w-24">格式</TableHead>
              <TableHead class="w-16 text-right">版本</TableHead>
              <TableHead>更新时间</TableHead>
              <TableHead class="w-56 text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-if="artifacts.length === 0">
              <TableCell colspan="6" class="h-16 text-center text-muted-foreground">
                {{ loading ? "加载中..." : "暂无文件，点击「上传本体文件」开始" }}
              </TableCell>
            </TableRow>
            <TableRow v-for="item in artifacts" :key="item.id">
              <TableCell class="font-medium">{{ item.name || item.id }}</TableCell>
              <TableCell class="text-muted-foreground">{{ item.artifactType }}</TableCell>
              <TableCell>
                <Badge variant="secondary">{{ item.format }}</Badge>
              </TableCell>
              <TableCell class="text-right text-muted-foreground">v{{ item.version }}</TableCell>
              <TableCell class="text-muted-foreground">
                {{ formatDateTime(item.updatedAt ?? undefined) }}
              </TableCell>
              <TableCell class="text-right">
                <Button variant="ghost" size="sm" :disabled="operating" @click="openView(item)">
                  查看
                </Button>
                <Button variant="ghost" size="sm" :disabled="operating" @click="openHistory(item)">
                  历史
                </Button>
                <Button variant="ghost" size="sm" :disabled="operating" @click="download(item)">
                  下载
                </Button>
                <Button
                  v-if="canWrite"
                  variant="ghost"
                  size="sm"
                  class="text-destructive"
                  :disabled="operatingIds.has(item.id)"
                  @click="openDelete(item)">
                  删除
                </Button>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </section>

    <Dialog :open="viewOpen" @update:open="viewOpen = $event">
      <DialogContent class="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{{ viewing?.name || viewing?.id }}</DialogTitle>
          <DialogDescription>
            v{{ viewing?.version }} · {{ viewing?.format }} · 更新于 {{ formatDateTime(viewing?.updatedAt ?? undefined) }}
          </DialogDescription>
        </DialogHeader>
        <pre
          class="max-h-96 overflow-auto rounded-md bg-muted p-3 font-mono text-xs"
          data-testid="artifact-view-content">{{ viewContent }}</pre>
        <DialogFooter>
          <Button variant="outline" @click="viewOpen = false">关闭</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <OntologyFileFormDialog ref="formDialogRef" @saved="refresh" />
    <OntologyFileHistoryDialog ref="historyDialogRef" />
  </div>
</template>

<script lang="ts" setup>
import { PlusIcon } from "lucide-vue-next";
import { computed, onMounted, ref, shallowRef } from "vue";
import { toast } from "vue-sonner";

import { Badge } from "@/components/ui/badge";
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
import { useUserStore } from "@/framework/stores";
import {
  deleteWorkspaceArtifact,
  downloadWorkspaceArtifact,
  getWorkspaceArtifact,
  listWorkspaceArtifacts,
  saveArtifactDownload,
  type WorkspaceArtifact,
} from "@/ontology/api/governance/workspaceArtifacts";
import { formatDateTime } from "@/ontology/components/om/common/member-options";
import OntologyFileFormDialog from "@/ontology/components/om/governance/ontology/OntologyFileFormDialog.vue";
import OntologyFileHistoryDialog from "@/ontology/components/om/governance/ontology/OntologyFileHistoryDialog.vue";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

defineOptions({ name: "OntologyFilesPanel" });

const userStore = useUserStore();
const messageBox = useMessageBox();
const canWrite = computed(() => userStore.hasPermission("ontology:artifact:write"));

const artifacts = ref<WorkspaceArtifact[]>([]);
const loading = ref(false);
const operating = ref(false);
const operatingIds = shallowRef(new Set<string>());
const formDialogRef = ref<InstanceType<typeof OntologyFileFormDialog>>();
const historyDialogRef = ref<InstanceType<typeof OntologyFileHistoryDialog>>();

const viewOpen = ref(false);
const viewing = ref<WorkspaceArtifact | null>(null);
const viewContent = ref("");

async function refresh() {
  loading.value = true;
  try {
    artifacts.value = await listWorkspaceArtifacts();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "文件列表加载失败");
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  formDialogRef.value?.openCreateDialog();
}

async function openView(target: WorkspaceArtifact) {
  operating.value = true;
  viewing.value = target;
  viewContent.value = "";
  viewOpen.value = true;
  try {
    // 列表行不含内容，查看前拉全量
    const full = await getWorkspaceArtifact(target.id);
    viewing.value = full;
    viewContent.value = full.content ?? "";
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "工件内容加载失败");
  } finally {
    operating.value = false;
  }
}

function openHistory(target: WorkspaceArtifact) {
  void historyDialogRef.value?.openDialog(target);
}

async function download(target: WorkspaceArtifact) {
  try {
    saveArtifactDownload(await downloadWorkspaceArtifact(target.id));
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "下载失败");
  }
}

function setOperating(id: string, operating: boolean) {
  const next = new Set(operatingIds.value);
  if (operating) {
    next.add(id);
  } else {
    next.delete(id);
  }
  operatingIds.value = next;
}

function openDelete(target: WorkspaceArtifact) {
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void remove(target).finally(done);
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确定删除「${target.name || target.id}」吗？版本历史与解析内容将一并清除。`,
    title: "确认删除",
    type: "warning",
  });
}

async function remove(target: WorkspaceArtifact) {
  setOperating(target.id, true);
  try {
    await deleteWorkspaceArtifact(target.id);
    toast.success("文件已删除");
    await refresh();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除失败");
  } finally {
    setOperating(target.id, false);
  }
}

onMounted(() => {
  void refresh();
});
</script>
