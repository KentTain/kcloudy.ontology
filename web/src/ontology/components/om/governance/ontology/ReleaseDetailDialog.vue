<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[80vh] flex-col sm:max-w-2xl">
      <DialogHeader class="shrink-0">
        <DialogTitle>版本详情：{{ detail?.version }}</DialogTitle>
        <DialogDescription>快照元数据、操作记录与发布校验结论。</DialogDescription>
      </DialogHeader>

      <div class="min-h-0 flex-1 overflow-y-auto" v-if="detail">
        <div class="grid gap-4">
          <section class="space-y-2">
            <h3 class="text-sm font-semibold">摘要</h3>
            <DescriptionList
              :items="[
                { label: '版本', value: detail.version },
                { label: '状态', value: statusLabel(detail.status) },
                { label: '快照三元组数', value: detail.tripleCount ?? '-' },
                { label: '创建时间', value: formatDateTime(detail.createdAt ?? undefined) },
                { label: '审核人', value: detail.reviewer || '未记录' },
                { label: '审核时间', value: detail.reviewedAt ? formatDateTime(detail.reviewedAt) : '未记录' },
                { label: '说明', value: detail.notes || '-' },
              ]"
              bordered />
          </section>

          <section class="space-y-2">
            <h3 class="text-sm font-semibold">操作记录</h3>
            <div class="overflow-hidden rounded-md border" v-if="detail.history?.length">
              <div class="grid grid-cols-[6rem_1fr_1fr_1.5fr] gap-2 border-b bg-muted/30 px-3 py-1.5 text-xs font-medium text-muted-foreground">
                <span>动作</span><span>操作人</span><span>时间</span><span>意见</span>
              </div>
              <div
                class="grid grid-cols-[6rem_1fr_1fr_1.5fr] gap-2 border-b px-3 py-1.5 text-sm last:border-b-0"
                :key="`${event.action}-${event.at}`"
                v-for="event in detail.history">
                <span class="font-medium">{{ event.action }}</span>
                <span class="truncate text-muted-foreground">{{ event.actor || "-" }}</span>
                <span class="truncate text-muted-foreground">{{ formatDateTime(event.at) }}</span>
                <span class="truncate text-muted-foreground" :title="event.comment ?? ''">{{ event.comment || "-" }}</span>
              </div>
            </div>
            <p class="text-sm text-muted-foreground" v-else>暂无操作记录。</p>
          </section>

          <section class="space-y-2">
            <h3 class="text-sm font-semibold">发布校验</h3>
            <div class="flex items-center gap-2 rounded-md border bg-muted/30 px-3 py-2" v-if="!detail.validated">
              <span class="text-sm text-muted-foreground">未校验</span>
              <Button size="sm" variant="outline" :disabled="validating" data-testid="release-detail-validate" @click="runValidate">
                <Loader2Icon class="size-4 animate-spin" v-if="validating" />
                发起校验
              </Button>
            </div>
            <div class="grid gap-2" v-else data-testid="release-detail-validation">
              <div class="flex items-center gap-2 rounded-md border bg-muted/30 px-3 py-2 text-sm">
                <Badge :variant="detail.validation?.rdf?.valid === false ? 'destructive' : 'success'">
                  {{ detail.validation?.rdf?.valid === false ? "RDF 校验未通过" : "RDF 校验通过" }}
                </Badge>
                <Badge v-if="detail.validation?.shacl?.conforms" variant="success">
                  SHACL 通过（违规 {{ detail.validation?.shacl?.violations ?? 0 }} 条）
                </Badge>
                <Badge v-else variant="destructive">SHACL 未通过</Badge>
              </div>
            </div>
          </section>
        </div>
      </div>

      <div class="flex min-h-32 items-center justify-center px-5" v-else-if="loading">
        <Loader2Icon class="size-5 animate-spin" />
      </div>
      <div class="px-5 py-4 text-sm text-destructive" v-else-if="errorMessage">{{ errorMessage }}</div>

      <DialogFooter class="shrink-0">
        <Button variant="outline" :disabled="!detail" data-testid="release-detail-raw" @click="rawOpen = true">
          查看完整字段与证据
        </Button>
        <Button variant="outline" :disabled="!detail" data-testid="release-detail-download" @click="downloadReport">
          <DownloadIcon class="size-4" />
          下载完整报告
        </Button>
        <Button variant="outline" @click="close">关闭</Button>
      </DialogFooter>

      <!-- 第二层：完整字段与证据 -->
      <Dialog :open="rawOpen" @update:open="rawOpen = $event">
        <DialogContent class="flex max-h-[70vh] flex-col sm:max-w-3xl">
          <DialogHeader class="shrink-0">
            <DialogTitle>完整字段与证据</DialogTitle>
            <DialogDescription>{{ detail?.version }} · 全量响应 JSON</DialogDescription>
          </DialogHeader>
          <pre class="min-h-0 flex-1 overflow-auto rounded-md border bg-muted/10 p-3 font-mono text-xs">{{ formatJson(detail) }}</pre>
          <DialogFooter class="shrink-0">
            <Button variant="outline" @click="rawOpen = false">关闭</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { DownloadIcon, Loader2Icon } from "@lucide/vue";
import { ref } from "vue";
import { toast } from "vue-sonner";

import {
  Badge,
  Button,
  DescriptionList,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components";
import { getWorkspaceRelease, validateWorkspaceRelease, type WorkspaceRelease } from "@/ontology/api/governance/workspaceReleases";
import { formatDateTime } from "@/ontology/components/om/common/member-options";

defineOptions({ name: "ReleaseDetailDialog" });

const STATUS_LABELS: Record<string, string> = {
  SNAPSHOT: "快照",
  APPROVED: "已审核",
  PUBLISHED: "已发布",
  ROLLED_BACK: "已回滚",
};

const open = ref(false);
const loading = ref(false);
const errorMessage = ref("");
const detail = ref<WorkspaceRelease | null>(null);
const validating = ref(false);
const rawOpen = ref(false);

function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? "未知";
}

function formatJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

async function openDetail(item: WorkspaceRelease) {
  open.value = true;
  loading.value = true;
  errorMessage.value = "";
  detail.value = null;
  rawOpen.value = false;
  try {
    detail.value = await getWorkspaceRelease(item.id);
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "版本详情加载失败";
  } finally {
    loading.value = false;
  }
}

async function runValidate() {
  if (!detail.value) {
    return;
  }
  validating.value = true;
  try {
    detail.value = await validateWorkspaceRelease(detail.value.id);
    toast.success("校验完成");
  } catch (error) {
    // 校验失败（RDF/SHACL 不过 400）：错误信息即结论
    toast.error(error instanceof Error ? error.message : "校验失败");
  } finally {
    validating.value = false;
  }
}

function downloadReport() {
  if (!detail.value) {
    return;
  }
  const blob = new Blob([formatJson(detail.value)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `release-${detail.value.version}-report.json`;
  anchor.click();
  URL.revokeObjectURL(url);
}

function close() {
  open.value = false;
}

function handleOpenChange(value: boolean) {
  open.value = value;
}

defineExpose({ openDetail });
</script>
