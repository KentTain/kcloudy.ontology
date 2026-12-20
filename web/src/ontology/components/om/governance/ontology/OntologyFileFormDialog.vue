<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-2xl">
      <DialogHeader>
        <DialogTitle>{{ isEdit ? "编辑工件" : "上传本体文件" }}</DialogTitle>
        <DialogDescription>
          源文件整文保存到工作区文件库；保存时由服务端解析入独立内容图（不发布进共享图），解析失败会拒绝保存。
        </DialogDescription>
      </DialogHeader>

      <form class="grid gap-4" @submit="onSubmit">
        <div class="grid grid-cols-2 gap-4">
          <FormField v-slot="{ componentField }" name="name" :validate-on-blur="false">
            <FormItem>
              <FormLabel>名称</FormLabel>
              <FormControl>
                <Input v-bind="componentField" placeholder="例如 订单域本体" :disabled="saving" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField v-slot="{ componentField }" name="artifactType" :validate-on-blur="false">
            <FormItem>
              <FormLabel><span class="text-destructive">*</span> 工件类型</FormLabel>
              <FormControl>
                <Input v-bind="componentField" placeholder="ONTOLOGY / SHAPES / VOCABULARY" :disabled="saving" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
        </div>

        <FormField
          v-slot="{ componentField }: { componentField: ComponentFieldBindingObject<any> & { value?: any } }"
          name="format"
          :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 格式</FormLabel>
            <FormControl>
              <UniversalSelect
                :model-value="formatOptions.find((option) => option.value === componentField.value)"
                :options="formatOptions"
                :disabled="saving"
                @update:model-value="componentField.onChange($event?.value)" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="content" :validate-on-blur="false">
          <FormItem>
            <div class="flex items-center justify-between">
              <FormLabel><span class="text-destructive">*</span> 源文件内容</FormLabel>
              <label
                class="inline-flex cursor-pointer items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
                data-testid="artifact-file-input-label">
                <UploadIcon class="size-3.5" />
                从本地文件读入
                <input
                  class="hidden"
                  type="file"
                  accept=".ttl,.rdf,.owl,.jsonld,.nt,.n3"
                  data-testid="artifact-file-input"
                  :disabled="saving"
                  @change="onFileChange" />
              </label>
            </div>
            <FormControl>
              <Textarea
                v-bind="componentField"
                class="min-h-48 font-mono text-xs"
                placeholder="粘贴 Turtle / RDF/XML / JSON-LD / N-Triples 原文"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <DialogFooter>
          <Button type="button" variant="outline" :disabled="saving" @click="close">取消</Button>
          <Button type="submit" :disabled="saving">
            <Loader2Icon v-if="saving" class="size-4 animate-spin" />
            保存
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon, UploadIcon } from "lucide-vue-next";
import { type ComponentFieldBindingObject, useForm } from "vee-validate";
import { ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";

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
import { FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  type ArtifactFormat,
  createWorkspaceArtifact,
  getWorkspaceArtifact,
  updateWorkspaceArtifact,
  type WorkspaceArtifact,
} from "@/ontology/api/governance/workspaceArtifacts";

defineOptions({ name: "OntologyFileFormDialog" });

const emit = defineEmits<{ saved: [] }>();

const formatOptions = [
  { label: "Turtle (.ttl)", value: "TURTLE" },
  { label: "RDF/XML (.rdf)", value: "RDFXML" },
  { label: "JSON-LD (.jsonld)", value: "JSONLD" },
  { label: "N-Triples (.nt)", value: "NTRIPLES" },
];

const open = ref(false);
const saving = ref(false);
const isEdit = ref(false);
const editing = ref<WorkspaceArtifact | null>(null);

const schema = z.object({
  name: z.string().optional(),
  artifactType: z.string().min(1, "工件类型必填"),
  format: z.enum(["TURTLE", "RDFXML", "JSONLD", "NTRIPLES"]),
  content: z.string().min(1, "源文件内容必填"),
});

const form = useForm({
  validationSchema: toTypedSchema(schema),
  initialValues: {
    name: "",
    artifactType: "ONTOLOGY",
    format: "TURTLE" as ArtifactFormat,
    content: "",
  },
});

async function openCreateDialog() {
  isEdit.value = false;
  editing.value = null;
  form.resetForm({ values: { name: "", artifactType: "ONTOLOGY", format: "TURTLE", content: "" } });
  open.value = true;
}

async function openEditDialog(target: WorkspaceArtifact) {
  isEdit.value = true;
  saving.value = true;
  open.value = true;
  try {
    // 列表行不含内容，编辑前拉全量
    const full = await getWorkspaceArtifact(target.id);
    editing.value = full;
    form.resetForm({
      values: {
        name: full.name ?? "",
        artifactType: full.artifactType,
        format: full.format,
        content: full.content ?? "",
      },
    });
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "工件加载失败");
    open.value = false;
  } finally {
    saving.value = false;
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

async function onFileChange(event: Event) {
  const target = event.target as HTMLInputElement;
  const file = target.files?.[0];
  if (!file) {
    return;
  }
  const text = await file.text();
  form.setFieldValue("content", text);
  if (!form.values.name) {
    form.setFieldValue("name", file.name.replace(/\.[^.]+$/, ""));
  }
  target.value = "";
}

const onSubmit = form.handleSubmit(async (values) => {
  saving.value = true;
  try {
    const name = values.name?.trim() ? values.name.trim() : null;
    if (isEdit.value && editing.value) {
      await updateWorkspaceArtifact(editing.value.id, {
        name,
        artifactType: values.artifactType,
        format: values.format,
        content: values.content,
        expectedVersion: editing.value.version,
      });
    } else {
      await createWorkspaceArtifact({
        name,
        artifactType: values.artifactType,
        format: values.format,
        content: values.content,
      });
    }
    toast.success(isEdit.value ? "工件已更新" : "工件已保存");
    open.value = false;
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "保存失败");
  } finally {
    saving.value = false;
  }
});

defineExpose({ openCreateDialog, openEditDialog });
</script>
