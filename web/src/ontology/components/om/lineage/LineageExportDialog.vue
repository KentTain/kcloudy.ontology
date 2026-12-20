<script lang="ts" setup>
import { computed, reactive, watch } from "vue";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { LineageExportType } from "./lineage-export";

const props = defineProps<{
  defaultFileName: string;
  loading?: boolean;
  open: boolean;
}>();

const emit = defineEmits<{
  export: [payload: { exportType: LineageExportType; fileName: string }];
  "update:open": [value: boolean];
}>();

const draft = reactive<{
  exportType: LineageExportType;
  fileName: string;
}>({
  exportType: "PNG",
  fileName: props.defaultFileName,
});

const extension = computed(() => draft.exportType.toLowerCase());
const canExport = computed(() => draft.fileName.trim().length > 0);

watch(
  () => [props.open, props.defaultFileName] as const,
  ([open, fileName]) => {
    if (open) {
      draft.exportType = "PNG";
      draft.fileName = fileName;
    }
  }
);

function submit() {
  if (!canExport.value) {
    return;
  }

  emit("export", {
    exportType: draft.exportType,
    fileName: draft.fileName.trim(),
  });
}
</script>

<template>
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent>
      <DialogHeader>
        <DialogTitle>导出血缘关系图</DialogTitle>
        <DialogDescription>选择导出类型并填写文件名称，导出内容为当前血缘画布中的节点和连线。</DialogDescription>
      </DialogHeader>

      <form class="grid gap-4 py-2" id="lineage-export-form" @submit.prevent="submit">
        <label class="grid gap-2 text-sm">
          <div class="flex items-center justify-between">
            <span>导出类型</span>
            <span class="text-xs text-muted-foreground">PNG</span>
          </div>
          <Select disabled v-model="draft.exportType">
            <SelectTrigger class="w-full">
              <SelectValue placeholder="选择导出类型" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="PNG">PNG</SelectItem>
            </SelectContent>
          </Select>
        </label>

        <label class="grid gap-2 text-sm">
          <span>文件名称</span>
          <div class="flex">
            <Input autocomplete="off" class="rounded-r-none" placeholder="请输入文件名称" v-model="draft.fileName" />
            <div class="flex h-9 items-center rounded-r-md border border-l-0 bg-muted px-3 text-sm text-muted-foreground">.{{ extension }}</div>
          </div>
        </label>
      </form>

      <DialogFooter>
        <Button type="button" variant="outline" :disabled="loading" @click="emit('update:open', false)">取消</Button>
        <Button form="lineage-export-form" type="submit" :disabled="loading || !canExport">
          {{ loading ? "导出中..." : "导出" }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
