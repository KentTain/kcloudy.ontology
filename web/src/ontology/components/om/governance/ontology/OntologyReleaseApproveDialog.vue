<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>审核版本快照</DialogTitle>
        <DialogDescription>
          审核通过后快照方可发布到生产图；审核人与意见将记入版本事件历史。
        </DialogDescription>
      </DialogHeader>

      <form class="grid gap-4" @submit="onSubmit">
        <div class="rounded-md bg-muted px-3 py-2 text-sm text-muted-foreground">
          {{ target?.version }} · {{ target?.notes || "无备注" }}
        </div>

        <FormField v-slot="{ componentField }" name="reviewer" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 审核人</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="审核人姓名" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="comment" :validate-on-blur="false">
          <FormItem>
            <FormLabel>审核意见</FormLabel>
            <FormControl>
              <Textarea
                v-bind="componentField"
                class="min-h-20"
                placeholder="审核结论说明（可选）"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <DialogFooter>
          <Button type="button" variant="outline" :disabled="saving" @click="close">取消</Button>
          <Button type="submit" :disabled="saving">
            <Loader2Icon v-if="saving" class="size-4 animate-spin" />
            通过审核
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
import {
  approveWorkspaceRelease,
  type WorkspaceRelease,
} from "@/ontology/api/governance/workspaceReleases";

defineOptions({ name: "OntologyReleaseApproveDialog" });

const emit = defineEmits<{ saved: [] }>();

const open = ref(false);
const saving = ref(false);
const target = ref<WorkspaceRelease | null>(null);

const schema = z.object({
  reviewer: z.string().min(1, "审核人必填"),
  comment: z.string().optional(),
});

const form = useForm({
  validationSchema: toTypedSchema(schema),
  initialValues: { reviewer: "", comment: "" },
});

async function openDialog(targetRelease: WorkspaceRelease) {
  target.value = targetRelease;
  form.resetForm({ values: { reviewer: "", comment: "" } });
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
  if (!target.value) {
    return;
  }
  saving.value = true;
  try {
    await approveWorkspaceRelease(target.value.id, {
      reviewer: values.reviewer.trim(),
      comment: values.comment?.trim() ? values.comment.trim() : null,
    });
    toast.success("审核已通过，快照可发布");
    open.value = false;
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "审核失败");
  } finally {
    saving.value = false;
  }
});

defineExpose({ openDialog });
</script>
