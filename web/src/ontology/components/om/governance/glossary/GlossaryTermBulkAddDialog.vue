<script lang="ts" setup>
/**
 * 批量添加术语对话框（glossaryTerm createMany）
 *
 * 每行一条：name[,displayName[,description]]（中英文逗号均可；仅一段时
 * name=displayName=该段，便于中文粘贴）。整批走 POST /glossaryTerms/createMany
 * （服务层逐条 create_term 语义、任一条失败整批回滚）。
 */
import { Loader2Icon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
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
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { type CreateGlossaryTerm, type Glossary, metadataClient } from "@/ontology/api/om";
import { GLOSSARY_NAME_REGEX, glossaryDisplayName, normalizeGlossaryFqn } from "./glossary-utils";

interface BulkTermRow {
  description?: string;
  displayName: string;
  name: string;
  line: number;
}

const props = defineProps<{
  glossary?: Glossary;
  open: boolean;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [created: number];
}>();

const saving = ref(false);
const bulkText = ref("");

const glossaryFqn = computed(() => (props.glossary ? normalizeGlossaryFqn(props.glossary) : ""));

const parsed = computed<{ errors: string[]; rows: BulkTermRow[] }>(() => {
  const rows: BulkTermRow[] = [];
  const errors: string[] = [];
  const seen = new Set<string>();
  const lines = bulkText.value.split(/\r?\n/);
  lines.forEach((rawLine, index) => {
    const line = rawLine.trim();
    if (!line) {
      return;
    }
    const parts = line.split(/[,，]/).map((part) => part.trim());
    const name = parts[0] ?? "";
    const lineNo = index + 1;
    if (!name) {
      errors.push(`第 ${lineNo} 行：术语名为空`);
      return;
    }
    if (!GLOSSARY_NAME_REGEX.test(name)) {
      errors.push(`第 ${lineNo} 行：术语名「${name}」含非法字符`);
      return;
    }
    if (seen.has(name)) {
      errors.push(`第 ${lineNo} 行：术语名「${name}」在本批中重复`);
      return;
    }
    seen.add(name);
    rows.push({
      description: parts[2]?.trim() || undefined,
      displayName: parts[1]?.trim() || name,
      line: lineNo,
      name,
    });
  });
  return { errors, rows };
});

const canSubmit = computed(
  () =>
    Boolean(props.glossary) &&
    parsed.value.rows.length > 0 &&
    parsed.value.errors.length === 0 &&
    !saving.value
);

watch(
  () => props.open,
  (open) => {
    if (open) {
      bulkText.value = "";
    }
  }
);

function handleClose(nextOpen: boolean) {
  if (!nextOpen && saving.value) {
    return;
  }
  emit("update:open", nextOpen);
}

async function handleSubmit() {
  if (!canSubmit.value || !props.glossary) {
    return;
  }
  saving.value = true;
  try {
    const bodies: CreateGlossaryTerm[] = parsed.value.rows.map((row) => ({
      description: row.description ?? "",
      displayName: row.displayName,
      glossary: glossaryFqn.value,
      name: row.name,
    }));
    const created = await metadataClient.api.glossary.createGlossaryTermsBulk(bodies);
    toast.success(`已批量创建 ${created.length} 个术语`);
    emit("saved", created.length);
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "批量创建术语失败");
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <Dialog :open="open" @update:open="handleClose">
    <DialogContent class="flex max-h-[90vh] max-w-3xl flex-col gap-0 p-0 sm:max-w-3xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>批量添加术语</DialogTitle>
        <DialogDescription>
          {{ glossary ? glossaryDisplayName(glossary) : "" }}：每行一条，格式
          术语名[,显示名[,描述]]（中英文逗号均可；仅一段时术语名即显示名）。
        </DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" @submit.prevent="handleSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-3">
            <div class="grid gap-2">
              <Label>术语列表</Label>
              <Textarea
                v-model="bulkText"
                class="min-h-56 font-mono text-sm"
                placeholder="订单
订单,订单主表
Customer,客户,客户主数据术语"
                :disabled="saving" />
              <p class="text-xs text-muted-foreground">
                共解析出
                <span class="font-medium text-foreground">{{ parsed.rows.length }}</span>
                条有效术语
                <span v-if="parsed.errors.length" class="text-destructive">
                  ，{{ parsed.errors.length }} 行有问题
                </span>
              </p>
            </div>
            <div class="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-xs" v-if="parsed.errors.length">
              <p class="mb-1 font-medium text-destructive">待修正（修正后才能提交）：</p>
              <p class="leading-5 text-destructive/90" v-for="message in parsed.errors" :key="message">
                {{ message }}
              </p>
            </div>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saving" @click="emit('update:open', false)">
            取消
          </Button>
          <Button type="submit" :disabled="!canSubmit">
            <Loader2Icon class="size-4 animate-spin" v-if="saving" />
            创建 {{ parsed.rows.length || "" }} 个术语
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
