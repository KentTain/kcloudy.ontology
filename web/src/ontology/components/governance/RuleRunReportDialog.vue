<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[80vh] flex-col sm:max-w-2xl">
      <DialogHeader class="shrink-0">
        <DialogTitle>{{ isDryRun ? "试运行报告" : "执行报告" }}：{{ report?.ruleName }}</DialogTitle>
        <DialogDescription>
          {{ isDryRun ? "差集预览：派生三元组仅预览未写入工作区图" : "执行完成：派生三元组已增量写回工作区图" }}
        </DialogDescription>
      </DialogHeader>

      <div class="min-h-0 flex-1 overflow-y-auto" v-if="report?.error">
        <div class="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive" data-testid="rule-report-error">
          {{ report.error }}
        </div>
      </div>

      <div class="min-h-0 flex-1 overflow-y-auto" v-else-if="report">
        <div class="grid gap-3">
          <!-- 摘要 -->
          <div class="flex flex-wrap items-center gap-2">
            <Badge v-for="item in summary" :key="item.label" :variant="item.variant">
              {{ item.label }}{{ item.value === undefined ? "" : ` ${item.value}` }}
            </Badge>
          </div>

          <Tabs v-model="activeTab" class="flex min-h-0 flex-1 flex-col gap-3">
            <TabsList class="w-fit">
              <TabsTrigger value="table" data-testid="rule-report-tab-table">结果表格</TabsTrigger>
              <TabsTrigger value="raw" data-testid="rule-report-tab-raw">完整字段与证据</TabsTrigger>
            </TabsList>
            <TabsContent class="mt-0" value="table">
              <ul class="space-y-1" v-if="triples.length">
                <li
                  v-for="(triple, index) in triples"
                  :key="index"
                  class="flex flex-wrap items-center gap-2 text-xs"
                  data-testid="rule-report-triple">
                  <span class="font-mono">{{ triple.subject }}</span>
                  <Badge variant="outline">{{ shortName(triple.predicate) }}</Badge>
                  <span class="font-mono">{{ triple.object }}</span>
                </li>
              </ul>
              <p v-else class="text-sm text-muted-foreground">
                {{ isDryRun ? "无新增三元组（派生结果已全部存在于工作区图）。" : "本次执行无新增派生三元组。" }}
              </p>
            </TabsContent>
            <TabsContent class="mt-0" value="raw">
              <pre class="max-h-80 overflow-auto rounded-md border bg-muted/10 p-3 font-mono text-xs" data-testid="rule-report-raw">{{ formatJson(report.result) }}</pre>
            </TabsContent>
          </Tabs>
        </div>
      </div>

      <DialogFooter class="shrink-0">
        <Button
          variant="outline"
          :disabled="!report?.result"
          data-testid="rule-report-download"
          @click="downloadReport">
          <DownloadIcon class="size-4" />
          下载完整报告
        </Button>
        <Button variant="outline" @click="close">关闭</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { DownloadIcon } from "@lucide/vue";
import { computed, ref } from "vue";

import {
  Badge,
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components";
import type {
  RuleDryRunResult,
  RuleExecuteResult,
} from "@/ontology/api/governance/workspaceRules";

defineOptions({ name: "RuleRunReportDialog" });

export interface RuleRunReport {
  kind: "dryRun" | "execute";
  ruleName: string;
  /** 运行失败时为 null：正文展示错误信息，下载禁用（验收 10） */
  result: RuleDryRunResult | RuleExecuteResult | null;
  error?: string;
}

const open = ref(false);
const report = ref<RuleRunReport | null>(null);
/** 每次运行回到结果表格页签（open 时重置） */
const activeTab = ref("table");

const isDryRun = computed(() => report.value?.kind === "dryRun");
const triples = computed(() => report.value?.result?.triples ?? []);

const summary = computed<Array<{ label: string; value?: number | string | boolean; variant: "default" | "secondary" | "destructive" | "outline" }>>(() => {
  const result = report.value?.result;
  if (!result) {
    return [];
  }
  if (isDryRun.value) {
    const dry = result as RuleDryRunResult;
    return [
      { label: "新增", value: dry.inferredTripleCount, variant: "default" },
      { label: "已截断", variant: "destructive" },
    ].filter((item) => item.label !== "已截断" || dry.truncated) as Array<{
      label: string;
      value?: number | string | boolean;
      variant: "default" | "secondary" | "destructive" | "outline";
    }>;
  }
  const executed = result as RuleExecuteResult;
  return [
    { label: "写入", value: executed.appliedTripleCount, variant: "default" },
    { label: "工作区共", value: executed.baseTripleCount, variant: "outline" },
    { label: "执行时间", value: executed.executedAt, variant: "secondary" },
  ];
});

function shortName(uri: string): string {
  const split = Math.max(uri.lastIndexOf("#"), uri.lastIndexOf("/"));
  return split >= 0 ? uri.slice(split + 1) : uri;
}

function formatJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

function openReport(next: RuleRunReport) {
  report.value = next;
  activeTab.value = "table";
  open.value = true;
}

function close() {
  open.value = false;
}

function handleOpenChange(value: boolean) {
  open.value = value;
}

function downloadReport() {
  if (!report.value) {
    return;
  }
  const blob = new Blob([formatJson(report.value.result)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `rule-${report.value.kind}-${report.value.ruleName}.json`;
  anchor.click();
  URL.revokeObjectURL(url);
}

defineExpose({ openReport });
</script>
