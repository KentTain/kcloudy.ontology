<script lang="ts" setup>
import { reactive, watch } from "vue";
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
import type { LineageConfig } from "@/ontology/api/om";

const props = defineProps<{
  config: LineageConfig;
  open: boolean;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  save: [config: LineageConfig];
}>();

const draft = reactive<LineageConfig>({ ...props.config });

watch(
  () => props.config,
  (value) => Object.assign(draft, value),
  { deep: true }
);

function save() {
  emit("save", {
    downstreamDepth: Number(draft.downstreamDepth) || 0,
    nodesPerLayer: Number(draft.nodesPerLayer) || 50,
    pipelineViewMode: draft.pipelineViewMode,
    upstreamDepth: Number(draft.upstreamDepth) || 0,
  });
}
</script>

<template>
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent>
      <DialogHeader>
        <DialogTitle>血缘配置</DialogTitle>
        <DialogDescription>调整上下游深度和每层节点数量，保存后会重新加载当前血缘。</DialogDescription>
      </DialogHeader>
      <div class="grid gap-4 py-2">
        <label class="grid gap-2 text-sm">
          <span>上游深度</span>
          <Input max="5" min="0" type="number" v-model.number="draft.upstreamDepth" />
        </label>
        <label class="grid gap-2 text-sm">
          <span>下游深度</span>
          <Input max="5" min="0" type="number" v-model.number="draft.downstreamDepth" />
        </label>
        <label class="grid gap-2 text-sm">
          <span>每层节点数</span>
          <Input max="200" min="10" type="number" v-model.number="draft.nodesPerLayer" />
        </label>
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" @click="emit('update:open', false)">取消</Button>
        <Button type="button" @click="save">保存</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
