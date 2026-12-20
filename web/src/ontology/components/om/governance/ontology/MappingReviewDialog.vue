<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>{{ decision === "ACCEPTED" ? "采纳映射" : "驳回映射" }}</DialogTitle>
        <DialogDescription>
          {{ decision === "ACCEPTED" ? "采纳后映射进入生效状态，可作为实例生成与推荐信号。" : "驳回后映射标记为已拒绝，可重新编辑提交评审。" }}
        </DialogDescription>
      </DialogHeader>

      <div class="grid gap-2 rounded-md border bg-muted/30 px-3 py-2 text-sm">
        <div class="truncate"><span class="text-muted-foreground">源字段：</span>{{ target?.sourceField }}</div>
        <div class="truncate"><span class="text-muted-foreground">目标属性：</span>{{ target?.targetPropertyId || target?.targetProperty }}</div>
        <div class="text-muted-foreground">当前版本 v{{ target?.version ?? "-" }}</div>
      </div>

      <form class="grid gap-4" @submit.prevent>
        <FormField v-slot="{ componentField }" name="comment" :validate-on-blur="false">
          <FormItem>
            <FormLabel>{{ decision === "REJECTED" ? "审核意见（必填）" : "审核意见（可选）" }}</FormLabel>
            <FormControl>
              <Textarea
                v-bind="componentField"
                :placeholder="decision === 'REJECTED' ? '请填写驳回原因' : '可补充采纳说明'"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <DialogFooter>
          <Button type="button" variant="outline" :disabled="saving" @click="close">取消</Button>
          <Button
            type="button"
            :class="decision === 'REJECTED' ? 'bg-destructive text-white hover:bg-destructive/90' : ''"
            :disabled="saving"
            @click="onSubmit">
            <Loader2Icon v-if="saving" class="size-4 animate-spin" />
            {{ decision === "ACCEPTED" ? "确认采纳" : "确认驳回" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "@lucide/vue";
import { useForm } from "vee-validate";
import { ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";

import {
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
  Textarea,
} from "@/components";
import {
  reviewWorkspaceMapping,
  type WorkspaceMapping,
} from "@/ontology/api/governance/workspaceMappings";

defineOptions({ name: "MappingReviewDialog" });

const emit = defineEmits<{ reviewed: [] }>();

const open = ref(false);
const saving = ref(false);
const decision = ref<"ACCEPTED" | "REJECTED">("ACCEPTED");
const target = ref<WorkspaceMapping | null>(null);

const schema = z.object({
  comment: z
    .string()
    .optional()
    .refine(
      (value) => decision.value !== "REJECTED" || Boolean(value && value.trim()),
      "驳回必须填写审核意见"
    ),
});

const form = useForm({
  validationSchema: toTypedSchema(schema),
  initialValues: { comment: "" },
});

function openReview(item: WorkspaceMapping, kind: "ACCEPTED" | "REJECTED") {
  target.value = item;
  decision.value = kind;
  form.resetForm({ values: { comment: "" } });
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
    await reviewWorkspaceMapping(target.value.id, {
      decision: decision.value,
      comment: values.comment?.trim() || null,
      expectedVersion: target.value.version,
    });
    toast.success(decision.value === "ACCEPTED" ? "映射已采纳" : "映射已驳回");
    open.value = false;
    emit("reviewed");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "审核提交失败");
  } finally {
    saving.value = false;
  }
});

defineExpose({ openReview });
</script>
