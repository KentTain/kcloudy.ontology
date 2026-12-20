<script lang="ts" setup>
import { computed, ref, watch } from "vue";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { MetadataAsset } from "@/ontology/api/om/schemas";

const props = defineProps<{
  asset?: MetadataAsset;
  open: boolean;
  submitting: boolean;
}>();

const emit = defineEmits<{
  save: [asset: MetadataAsset, displayName: string];
  "update:open": [value: boolean];
}>();

const displayName = ref("");
const error = ref("");

const name = computed(() => props.asset?.name || props.asset?.fullyQualifiedName || "-");

watch(
  () => props.asset,
  (asset) => {
    displayName.value = asset?.displayName || "";
    error.value = "";
  },
  { immediate: true }
);

function closeDialog(value: boolean) {
  if (!props.submitting) {
    emit("update:open", value);
  }
}

function submit() {
  if (!props.asset) {
    return;
  }

  if (!displayName.value.trim()) {
    error.value = "显示名称不能为空";
    return;
  }

  error.value = "";
  emit("save", props.asset, displayName.value);
}
</script>

<template>
  <AlertDialog :open="open" @update:open="closeDialog">
    <AlertDialogContent>
      <AlertDialogHeader>
        <AlertDialogTitle>编辑资产名称</AlertDialogTitle>
        <AlertDialogDescription>名称字段只读，仅允许修改显示名称。</AlertDialogDescription>
      </AlertDialogHeader>

      <div class="grid gap-4">
        <label class="grid gap-2 text-sm">
          <span class="font-medium">名称</span>
          <Input disabled :model-value="name" />
        </label>
        <label class="grid gap-2 text-sm">
          <span class="font-medium">显示名称</span>
          <Input placeholder="输入显示名称" v-model="displayName" :disabled="submitting" />
        </label>
        <p class="text-sm text-destructive" v-if="error">{{ error }}</p>
      </div>

      <AlertDialogFooter>
        <AlertDialogCancel :disabled="submitting">取消</AlertDialogCancel>
        <Button type="button" :disabled="submitting" @click="submit">
          {{ submitting ? "保存中..." : "保存" }}
        </Button>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
</template>
