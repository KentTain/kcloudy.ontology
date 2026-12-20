<template>
  <div class="flex h-full min-h-0 flex-col gap-4 overflow-y-auto">
    <section class="flex flex-col gap-2">
      <div class="flex items-center justify-between gap-2">
        <div>
          <h2 class="text-sm font-semibold">版本发布</h2>
          <p class="text-xs text-muted-foreground">
            快照 → 审核 → 发布：快照图不可变，发布将整图替换生产图，支持回滚到任意快照。
          </p>
        </div>
        <Button v-if="canWrite" size="sm" data-testid="release-create" @click="openCreate">
          <PlusIcon class="size-4" />
          创建快照
        </Button>
      </div>
      <div class="rounded-md border">
        <Table data-testid="release-table">
          <TableHeader>
            <TableRow>
              <TableHead class="w-24">版本</TableHead>
              <TableHead class="w-28">状态</TableHead>
              <TableHead class="w-24 text-right">三元数</TableHead>
              <TableHead>创建时间</TableHead>
              <TableHead>备注</TableHead>
              <TableHead class="w-64 text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-if="releases.length === 0">
              <TableCell colspan="6" class="h-16 text-center text-muted-foreground">
                {{ loading ? "加载中..." : "暂无版本快照，点击「创建快照」开始" }}
              </TableCell>
            </TableRow>
            <TableRow v-for="item in releases" :key="item.id">
              <TableCell class="font-medium">{{ item.version }}</TableCell>
              <TableCell>
                <Badge :variant="statusVariant(item.status)">{{ statusLabel(item.status) }}</Badge>
              </TableCell>
              <TableCell class="text-right text-muted-foreground">
                {{ item.tripleCount ?? "-" }}
              </TableCell>
              <TableCell class="text-muted-foreground">
                {{ formatDateTime(item.createdAt ?? undefined) }}
              </TableCell>
              <TableCell class="max-w-40 truncate text-muted-foreground" :title="item.notes || ''">
                {{ item.notes || "-" }}
              </TableCell>
              <TableCell class="text-right">
                <Button variant="ghost" size="sm" :disabled="operating" @click="openDetail(item)">
                  详情
                </Button>
                <Button variant="ghost" size="sm" :disabled="operating" @click="openDiff(item)">
                  Diff
                </Button>
                <Button variant="ghost" size="sm" :disabled="operating" @click="download(item)">
                  下载
                </Button>
                <template v-if="canWrite">
                  <Button
                    v-if="item.status === 'SNAPSHOT'"
                    variant="ghost"
                    size="sm"
                    :disabled="operating"
                    @click="openApprove(item)">
                    审核
                  </Button>
                  <Button
                    v-if="item.status === 'APPROVED'"
                    variant="ghost"
                    size="sm"
                    :disabled="operating"
                    @click="publish(item)">
                    发布
                  </Button>
                  <Button
                    v-if="item.status === 'PUBLISHED'"
                    variant="ghost"
                    size="sm"
                    :disabled="operating"
                    @click="rollback(item)">
                    回滚
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    class="text-destructive"
                    :disabled="operating"
                    @click="openDelete(item)">
                    删除
                  </Button>
                </template>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </section>

    <Dialog :open="diffOpen" @update:open="diffOpen = $event">
      <DialogContent class="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>工作区与快照差异</DialogTitle>
          <DialogDescription>
            {{ diffing?.version }} · 新增 {{ diff?.addedReturned ?? 0 }} 条 / 移除
            {{ diff?.removedReturned ?? 0 }} 条三元组
            <template v-if="diff?.truncated">（已达上限截断）</template>
          </DialogDescription>
        </DialogHeader>
        <div class="grid max-h-96 gap-3 overflow-auto">
          <div v-if="diff?.added?.length" class="grid gap-1">
            <p class="text-xs font-medium text-emerald-600">新增（工作区有、快照无）</p>
            <pre
              class="overflow-auto rounded-md bg-muted p-3 font-mono text-xs"
              data-testid="release-diff-added">{{ renderTriples(diff.added) }}</pre>
          </div>
          <div v-if="diff?.removed?.length" class="grid gap-1">
            <p class="text-xs font-medium text-destructive">移除（快照有、工作区无）</p>
            <pre
              class="overflow-auto rounded-md bg-muted p-3 font-mono text-xs"
              data-testid="release-diff-removed">{{ renderTriples(diff.removed) }}</pre>
          </div>
          <p
            v-if="diff && !diff.added.length && !diff.removed.length"
            class="text-center text-sm text-muted-foreground">
            工作区与快照内容一致，无差异。
          </p>
        </div>
        <DialogFooter>
          <Button variant="outline" @click="diffOpen = false">关闭</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <OntologyReleaseCreateDialog ref="createDialogRef" @saved="refresh" />
    <OntologyReleaseApproveDialog ref="approveDialogRef" @saved="refresh" />
    <ReleaseDetailDialog ref="detailDialogRef" />
  </div>
</template>

<script lang="ts" setup>
import { PlusIcon } from "lucide-vue-next";
import { computed, onMounted, ref } from "vue";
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
import { saveArtifactDownload } from "@/ontology/api/governance/workspaceArtifacts";
import {
  deleteWorkspaceRelease,
  diffWorkspaceRelease,
  downloadWorkspaceRelease,
  listWorkspaceReleases,
  publishWorkspaceRelease,
  type ReleaseDiff,
  type ReleaseDiffTriple,
  type ReleaseStatus,
  rollbackWorkspaceRelease,
  type WorkspaceRelease,
} from "@/ontology/api/governance/workspaceReleases";
import { formatDateTime } from "@/ontology/components/om/common/member-options";
import OntologyReleaseApproveDialog from "@/ontology/components/om/governance/ontology/OntologyReleaseApproveDialog.vue";
import OntologyReleaseCreateDialog from "@/ontology/components/om/governance/ontology/OntologyReleaseCreateDialog.vue";
import ReleaseDetailDialog from "@/ontology/components/om/governance/ontology/ReleaseDetailDialog.vue";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

defineOptions({ name: "OntologyReleasesPanel" });

const STATUS_LABELS: Record<string, string> = {
  SNAPSHOT: "快照",
  APPROVED: "已审核",
  PUBLISHED: "已发布",
  ROLLED_BACK: "已回滚",
};

const userStore = useUserStore();
const messageBox = useMessageBox();
const canWrite = computed(() => userStore.hasPermission("ontology:release:write"));

const releases = ref<WorkspaceRelease[]>([]);
const loading = ref(false);
const operating = ref(false);
const createDialogRef = ref<InstanceType<typeof OntologyReleaseCreateDialog>>();
const approveDialogRef = ref<InstanceType<typeof OntologyReleaseApproveDialog>>();
const detailDialogRef = ref<InstanceType<typeof ReleaseDetailDialog>>();

function openDetail(target: WorkspaceRelease) {
  detailDialogRef.value?.openDetail(target);
}

const diffOpen = ref(false);
const diffing = ref<WorkspaceRelease | null>(null);
const diff = ref<ReleaseDiff | null>(null);

function statusLabel(status: ReleaseStatus): string {
  return (status && STATUS_LABELS[status]) || "未知";
}

function statusVariant(status: ReleaseStatus): "default" | "secondary" | "destructive" | "outline" {
  if (status === "PUBLISHED") {
    return "default";
  }
  if (status === "ROLLED_BACK") {
    return "destructive";
  }
  if (status === "SNAPSHOT") {
    return "secondary";
  }
  return "outline";
}

function renderTriples(triples: ReleaseDiffTriple[]): string {
  return triples
    .map((triple) => `${triple.s.value} ${triple.p.value} ${triple.o.value}`)
    .join("\n");
}

async function refresh() {
  loading.value = true;
  try {
    releases.value = await listWorkspaceReleases();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "版本列表加载失败");
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  createDialogRef.value?.openDialog();
}

function openApprove(target: WorkspaceRelease) {
  approveDialogRef.value?.openDialog(target);
}

async function openDiff(target: WorkspaceRelease) {
  operating.value = true;
  diffing.value = target;
  diff.value = null;
  diffOpen.value = true;
  try {
    diff.value = await diffWorkspaceRelease(target.id);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "差异计算失败");
  } finally {
    operating.value = false;
  }
}

async function download(target: WorkspaceRelease) {
  try {
    saveArtifactDownload(await downloadWorkspaceRelease(target.id));
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "下载失败");
  }
}

async function runStatusAction(
  target: WorkspaceRelease,
  action: (id: string) => Promise<WorkspaceRelease>,
  successText: string
) {
  operating.value = true;
  try {
    await action(target.id);
    toast.success(successText);
    await refresh();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "操作失败");
  } finally {
    operating.value = false;
  }
}

function publish(target: WorkspaceRelease) {
  void runStatusAction(target, publishWorkspaceRelease, "快照已发布到生产图");
}

function rollback(target: WorkspaceRelease) {
  void runStatusAction(target, rollbackWorkspaceRelease, "生产图已回滚到该快照");
}

function openDelete(target: WorkspaceRelease) {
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
    content: `确定删除快照「${target.version}」吗？快照图与事件历史将一并清除。`,
    title: "确认删除",
    type: "warning",
  });
}

async function remove(target: WorkspaceRelease) {
  operating.value = true;
  try {
    await deleteWorkspaceRelease(target.id);
    toast.success("快照已删除");
    await refresh();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除失败");
  } finally {
    operating.value = false;
  }
}

onMounted(() => {
  void refresh();
});
</script>
