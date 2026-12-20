<script setup lang="ts">
/**
 * 发布公告弹窗（C10 余项 B1 尾巴，组 3）：对目标实体发布公告（时间窗横幅）。
 * name 必填 + 起止日期必填且 end > start；DateInput yyyy-mm-dd → epoch 毫秒。
 * 门控 ontology:task:write 由挂载方负责（与发起请求同门）。
 */

import { ref, watch } from "vue";

import { Button, DateInput, Input, Modal, Textarea } from "@/components";
import { getErrorMessage, notifySuccess } from "@/framework/utils/feedback";
import { createAnnouncement } from "@/ontology/api/collaboration/announcements";
import { buildEntityLink } from "@/ontology/api/collaboration/tasks";

interface Props {
  open: boolean;
  entityType: string;
  entityFqn: string;
}

const props = defineProps<Props>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  created: [];
}>();

const form = ref({
  name: "",
  displayName: "",
  description: "",
  startTime: "",
  endTime: "",
});
const submitting = ref(false);
const formError = ref("");

watch(
  () => props.open,
  (open) => {
    if (open) {
      form.value = { name: "", displayName: "", description: "", startTime: "", endTime: "" };
      formError.value = "";
    }
  },
  { immediate: true }
);

async function handleSubmit() {
  if (submitting.value) return;
  if (!form.value.name.trim()) {
    formError.value = "请填写公告名称";
    return;
  }
  if (!form.value.startTime || !form.value.endTime) {
    formError.value = "请选择生效与失效时间";
    return;
  }
  const startTime = new Date(form.value.startTime).getTime();
  const endTime = new Date(form.value.endTime).getTime();
  if (endTime <= startTime) {
    formError.value = "失效时间必须晚于生效时间";
    return;
  }
  submitting.value = true;
  formError.value = "";
  try {
    await createAnnouncement({
      name: form.value.name.trim(),
      displayName: form.value.displayName.trim() || undefined,
      description: form.value.description.trim() || undefined,
      entityLink: buildEntityLink(props.entityType, props.entityFqn),
      startTime,
      endTime,
    });
    notifySuccess("公告已发布");
    emit("created");
    emit("update:open", false);
  } catch (error) {
    formError.value = getErrorMessage(error, "发布失败");
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    title="发布公告"
    data-testid="announcement-form-dialog"
    @update:model-value="(value: boolean) => emit('update:open', value)"
  >
    <div class="space-y-3 py-2" data-testid="announcement-form">
      <div>
        <label class="mb-1 block text-xs font-medium">公告名称 *</label>
        <Input v-model="form.name" placeholder="如 维护公告" data-testid="announcement-name-input" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">显示名</label>
        <Input v-model="form.displayName" placeholder="横幅标题（缺省用名称）" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">内容</label>
        <Textarea
          v-model="form.description"
          class="min-h-20"
          placeholder="公告内容（Markdown，横幅内展示）"
        />
      </div>
      <div class="grid grid-cols-2 gap-3">
        <div>
          <label class="mb-1 block text-xs font-medium">生效时间 *</label>
          <DateInput v-model="form.startTime" class="w-full" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">失效时间 *</label>
          <DateInput v-model="form.endTime" class="w-full" />
        </div>
      </div>
      <p v-if="formError" class="text-xs text-destructive" data-testid="announcement-form-error">
        {{ formError }}
      </p>
      <p class="text-xs text-muted-foreground">
        公告在生效时间窗内于实体详情页顶部横幅展示，时间窗过后自动隐藏。
      </p>
    </div>
    <template #footer>
      <Button variant="outline" :disabled="submitting" @click="emit('update:open', false)">
        取消
      </Button>
      <Button :disabled="submitting" data-testid="submit-announcement" @click="handleSubmit">
        发布公告
      </Button>
    </template>
  </Modal>
</template>
