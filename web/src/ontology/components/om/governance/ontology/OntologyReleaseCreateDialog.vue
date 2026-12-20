<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>创建版本快照</DialogTitle>
        <DialogDescription>
          复制当前工作区（建模内容与文件库解析结果）到不可变命名图；快照不会发布到生产图。
        </DialogDescription>
      </DialogHeader>

      <form class="grid gap-4" @submit="onSubmit">
        <FormField v-slot="{ componentField }" name="version" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 版本号</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="例如 v1.0" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="notes" :validate-on-blur="false">
          <FormItem>
            <FormLabel>备注</FormLabel>
            <FormControl>
              <Textarea
                v-bind="componentField"
                class="min-h-20"
                placeholder="本次快照的变更说明（可选）"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <DialogFooter>
          <Button type="button" variant="outline" :disabled="saving" @click="close">取消</Button>
          <Button type="submit" :disabled="saving">
            <Loader2Icon v-if="saving" class="size-4 animate-spin" />
            创建快照
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";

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
import { createWorkspaceRelease } from "@/ontology/api/governance/workspaceReleases";

defineOptions({ name: "OntologyReleaseCreateDialog" });

const emit = defineEmits<{ saved: [] }>();

const open = ref(false);
const saving = ref(false);

const schema = z.object({
  version: z.string().min(1, "版本号必填"),
  notes: z.string().optional(),
});

const form = useForm({
  validationSchema: toTypedSchema(schema),
  initialValues: { version: "", notes: "" },
});

async function openDialog() {
  form.resetForm({ values: { version: "", notes: "" } });
  open.value = true;
}

function close() {
  open.value = false;
}

function handleOpenChange(value: boolean) {
  if (!value) {
    close();
  }
}

const onSubmit = form.handleSubmit(async (values) => {
  saving.value = true;
  try {
    await createWorkspaceRelease({
      version: values.version.trim(),
      notes: values.notes?.trim() ? values.notes.trim() : null,
    });
    toast.success("版本快照已创建");
    open.value = false;
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "创建快照失败");
  } finally {
    saving.value = false;
  }
});

defineExpose({ openDialog });
</script>
