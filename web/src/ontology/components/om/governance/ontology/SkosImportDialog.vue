<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>从术语库导入</DialogTitle>
        <DialogDescription>
          选择一个术语库，将其术语按确定性身份导入为 SKOS 概念（含体系）；重复导入按同一身份覆盖更新。
        </DialogDescription>
      </DialogHeader>

      <div class="grid gap-4">
        <div class="grid gap-2">
          <span class="text-sm font-medium"><span class="text-destructive">*</span> 术语库</span>
          <UniversalSelect
            v-model="selectedGlossary"
            clearable
            empty-text="暂无术语库"
            placeholder="选择术语库"
            :loading="glossaryLoading"
            loading-text="加载术语库中..."
            :options="glossaries"
            label-key="displayName"
            value-key="id"
            :disabled="importing"
            @update:model-value="(value) => onGlossaryChange(Array.isArray(value) ? (value[0] ?? null) : value)" />
        </div>

        <div v-if="termsLoading" class="text-sm text-muted-foreground" data-testid="skos-import-terms-loading">
          加载术语中...
        </div>
        <div v-else-if="selectedGlossary" class="rounded-md border p-3" data-testid="skos-import-preview">
          <p class="text-sm">
            将导入 <span class="font-semibold">{{ terms.length }}</span> 个术语
          </p>
          <p v-if="terms.length" class="mt-1 line-clamp-2 text-xs text-muted-foreground">
            {{ terms.map((term) => term.displayName || term.name).join("、") }}
          </p>
          <p v-else class="mt-1 text-xs text-muted-foreground">该术语库暂无术语，无法导入。</p>
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" :disabled="importing" @click="close">取消</Button>
          <Button type="button" :disabled="importing || !terms.length" data-testid="skos-import-submit" @click="submit">
            <Loader2Icon v-if="importing" class="size-4 animate-spin" />
            导入
          </Button>
        </DialogFooter>
      </div>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { Loader2Icon } from "lucide-vue-next";
import { ref } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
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
  type GlossaryImportPayload,
  importWorkspaceConceptsFromGlossary,
} from "@/ontology/api/governance/workspaceSkos";
import { glossary } from "@/ontology/api/om/definition/glossary";
import type { Glossary, GlossaryTerm } from "@/ontology/api/om/schemas/glossary";

defineOptions({ name: "SkosImportDialog" });

const emit = defineEmits<{ saved: [] }>();

const open = ref(false);
const importing = ref(false);
const glossaries = ref<Glossary[]>([]);
const glossaryLoading = ref(false);
const selectedGlossary = ref<Glossary | null>(null);
const terms = ref<GlossaryTerm[]>([]);
const termsLoading = ref(false);

async function openDialog() {
  selectedGlossary.value = null;
  terms.value = [];
  open.value = true;
  glossaryLoading.value = true;
  try {
    const page = await glossary.listGlossaries({ limit: 1000 });
    glossaries.value = page.data;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "术语库列表加载失败");
  } finally {
    glossaryLoading.value = false;
  }
}

async function onGlossaryChange(target: Glossary | null) {
  terms.value = [];
  if (!target?.id) {
    return;
  }
  termsLoading.value = true;
  try {
    // 后端 glossary/glossaryFqn 参数为 FQN 前缀过滤（Gv1/Gv3），传 id 恒空
    const page = await glossary.listGlossaryTerms({
      glossaryFqn: target.fullyQualifiedName || target.name,
      limit: 1000,
    });
    terms.value = page.data;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "术语列表加载失败");
  } finally {
    termsLoading.value = false;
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

async function submit() {
  const source = selectedGlossary.value;
  if (!source || !terms.value.length) {
    return;
  }
  importing.value = true;
  try {
    const payload: GlossaryImportPayload = {
      glossary: { displayName: source.displayName ?? null, name: source.name ?? null },
      glossaryFqn: source.fullyQualifiedName ?? source.name ?? null,
      terms: terms.value.map((term) => ({
        fqn: term.fullyQualifiedName ?? null,
        fullyQualifiedName: term.fullyQualifiedName ?? null,
        name: term.name ?? null,
        displayName: term.displayName ?? null,
        parentFqn: term.parent?.fullyQualifiedName ?? null,
        parent: term.parent?.fullyQualifiedName ?? null,
        description: term.description ?? null,
        synonyms: term.synonyms ?? [],
      })),
    };
    const result = await importWorkspaceConceptsFromGlossary(payload);
    toast.success(`已导入 ${result.imported} 个术语为 SKOS 概念`);
    open.value = false;
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "导入失败");
  } finally {
    importing.value = false;
  }
}

defineExpose({ openDialog });
</script>
