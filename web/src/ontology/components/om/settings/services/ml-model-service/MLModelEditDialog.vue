<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[80vh] flex-col sm:max-w-lg">
      <DialogHeader class="shrink-0">
        <DialogTitle>编辑模型</DialogTitle>
        <DialogDescription class="break-all">{{ identity?.fullyQualifiedName }}</DialogDescription>
      </DialogHeader>

      <form class="min-h-0 flex-1 overflow-y-auto grid gap-4 pr-1" @submit.prevent>
        <FormField v-slot="{ componentField }" name="displayName" :validate-on-blur="false">
          <FormItem>
            <FormLabel>显示名</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="模型展示名" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="description" :validate-on-blur="false">
          <FormItem>
            <FormLabel>描述</FormLabel>
            <FormControl>
              <Textarea v-bind="componentField" placeholder="模型用途说明" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="algorithm" :validate-on-blur="false">
          <FormItem>
            <FormLabel>算法</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="例如 RandomForestClassifier" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="target" :validate-on-blur="false">
          <FormItem>
            <FormLabel>预测目标</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="例如 churn" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="hyperParameters" :validate-on-blur="false">
          <FormItem>
            <FormLabel>超参数（JSON 对象）</FormLabel>
            <FormControl>
              <Textarea
                v-bind="componentField"
                class="font-mono text-xs"
                data-testid="mlmodel-hyper-params"
                placeholder='例如 {"n_estimators": 200}'
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>
      </form>

      <DialogFooter class="shrink-0">
        <Button type="button" variant="outline" :disabled="saving" @click="close">取消</Button>
        <Button type="button" :disabled="saving" data-testid="mlmodel-edit-save" @click="onSubmit">
          <Loader2Icon v-if="saving" class="size-4 animate-spin" />
          保存
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "@lucide/vue";
import { useForm } from "vee-validate";
import { ref, watch } from "vue";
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
  Input,
} from "@/components";
import { metadataClient } from "@/ontology/api/om";

defineOptions({ name: "MLModelEditDialog" });

interface MlModelIdentity {
  algorithm?: string;
  description?: string;
  displayName?: string;
  id?: string;
  mlHyperParameters?: Record<string, unknown>;
  target?: string;
}

const props = withDefaults(
  defineProps<{
    identity?: MlModelIdentity | null;
    open?: boolean;
  }>(),
  {
    identity: null,
    open: false,
  }
);

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [];
}>();

const saving = ref(false);

const schema = z.object({
  algorithm: z.string(),
  description: z.string(),
  displayName: z.string(),
  hyperParameters: z
    .string()
    .refine((value) => {
      if (!value.trim()) {
        return true;
      }
      try {
        const parsed: unknown = JSON.parse(value);
        return Boolean(parsed) && typeof parsed === "object" && !Array.isArray(parsed);
      } catch {
        return false;
      }
    }, "超参数须为 JSON 对象"),
  target: z.string(),
});

const form = useForm({
  validationSchema: toTypedSchema(schema),
  initialValues: {
    algorithm: "",
    description: "",
    displayName: "",
    hyperParameters: "",
    target: "",
  },
});

function openEditor() {
  const item = props.identity ?? {};
  form.resetForm({
    values: {
      algorithm: item.algorithm ?? "",
      description: item.description ?? "",
      displayName: item.displayName ?? "",
      hyperParameters: item.mlHyperParameters
        ? JSON.stringify(item.mlHyperParameters, null, 2)
        : "",
      target: item.target ?? "",
    },
  });
}

function close() {
  emit("update:open", false);
}

function handleOpenChange(value: boolean) {
  if (value) {
    openEditor();
    return;
  }
  close();
}

/** json-patch 语义：键已存在 replace、首次设置 add、清空 remove（平台 json_patch 同律） */
function isBlank(value: unknown): boolean {
  return value === undefined || value === null || value === "";
}

function valuesEqual(left: unknown, right: unknown): boolean {
  const normalize = (value: unknown) => (isBlank(value) ? null : value);
  return JSON.stringify(normalize(left)) === JSON.stringify(normalize(right));
}

function buildPatch(
  current: Record<string, unknown>,
  next: Record<string, unknown>,
  keys: string[]
): Array<{ op: "add" | "remove" | "replace"; path: string; value?: unknown }> {
  return keys.flatMap((key) => {
    const prev = current[key];
    const nextValue = next[key];
    if (valuesEqual(prev, nextValue)) {
      return [];
    }
    const path = `/${key}`;
    if (isBlank(nextValue)) {
      return [{ op: "remove" as const, path }];
    }
    return [
      {
        // 键位有非空旧值 → replace；首次设置（无键或旧值空白）→ add
        op: (!isBlank(prev) ? "replace" : "add") as "add" | "replace",
        path,
        value: nextValue,
      },
    ];
  });
}

const onSubmit = form.handleSubmit(async (values) => {
  const item = props.identity;
  if (!item?.id) {
    toast.error("缺少模型标识，无法保存");
    return;
  }
  let hyperParameters: Record<string, unknown> | undefined;
  if (values.hyperParameters.trim()) {
    hyperParameters = JSON.parse(values.hyperParameters) as Record<string, unknown>;
  }
  const next = {
    algorithm: values.algorithm.trim() || undefined,
    description: values.description.trim() || undefined,
    displayName: values.displayName.trim() || undefined,
    mlHyperParameters: hyperParameters,
    target: values.target.trim() || undefined,
  };
  const patch = buildPatch(
    {
      algorithm: item.algorithm,
      description: item.description,
      displayName: item.displayName,
      mlHyperParameters: item.mlHyperParameters,
      target: item.target,
    },
    next,
    ["displayName", "description", "algorithm", "target", "mlHyperParameters"]
  );
  if (!patch.length) {
    toast.info("内容未变化");
    return;
  }
  saving.value = true;
  try {
    await metadataClient.api.explore.patchAsset("mlmodel", item.id, patch);
    toast.success("模型已更新");
    close();
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "保存失败");
  } finally {
    saving.value = false;
  }
});

watch(
  () => props.open,
  (value) => {
    if (value) {
      openEditor();
    }
  },
  { immediate: true }
);
</script>
