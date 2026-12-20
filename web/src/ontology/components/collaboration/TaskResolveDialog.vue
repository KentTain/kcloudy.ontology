<script setup lang="ts">
/**
 * 任务处理弹窗（C10-B1 5.3）：resolve 表单 + 任务评论区
 * resolutionType（Approved/Rejected）+ comment；DescriptionUpdate/TagUpdate
 * 显示 newValue 可改区（缺省回填创建时建议值，resolve 携带值优先）。
 * 评论区加载/发评（仅登录态），本人评论可删。
 */

import { computed, ref, watch } from "vue";

import { Badge, Button, Input, Modal, Textarea } from "@/components";
import { useUserStore } from "@/framework/stores";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  addTaskComment,
  deleteTaskComment,
  listTaskComments,
  type OmTask,
  resolveTask,
  type TaskComment,
} from "@/ontology/api/collaboration/tasks";
import MentionText from "@/ontology/components/collaboration/MentionText.vue";

interface Props {
  open: boolean;
  task: OmTask | null;
}

const props = defineProps<Props>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  resolved: [task: OmTask];
}>();

const userStore = useUserStore();
const currentUserId = computed(() => userStore.userInfo?.id ?? "");

const STATUS_VARIANTS: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  Open: "secondary",
  Approved: "default",
  Rejected: "destructive",
  Completed: "outline",
  Cancelled: "outline",
};

/** 创建时建议值（payload.newValue：描述为字符串，标签为 {tagFqn: state} 映射） */
const suggestedNewValue = computed<string>(() => {
  const value = props.task?.payload?.newValue;
  if (typeof value === "string") return value;
  if (value && typeof value === "object") return Object.keys(value).join(", ");
  return "";
});

const resolutionType = ref<"Approved" | "Rejected">("Approved");
const comment = ref("");
const newValue = ref("");
const submitting = ref(false);
const formError = ref("");

// ========== 评论区 ==========

const comments = ref<TaskComment[]>([]);
const commentsLoading = ref(false);
const newComment = ref("");
const commentBusy = ref(false);

watch(
  () => props.open,
  (open) => {
    if (open && props.task) {
      resolutionType.value = "Approved";
      comment.value = "";
      newValue.value = suggestedNewValue.value;
      formError.value = "";
      newComment.value = "";
      void loadComments();
    }
  },
  // 直接以 open=true 挂载（测试/编程式打开）也要回填与加载
  { immediate: true }
);

async function loadComments() {
  if (!props.task) return;
  commentsLoading.value = true;
  try {
    comments.value = await listTaskComments(props.task.id);
  } catch (error) {
    notifyError(getErrorMessage(error, "评论加载失败"));
  } finally {
    commentsLoading.value = false;
  }
}

async function handleAddComment() {
  const message = newComment.value.trim();
  if (!message || !props.task || commentBusy.value) return;
  commentBusy.value = true;
  try {
    await addTaskComment(props.task.id, message);
    newComment.value = "";
    await loadComments();
  } catch (error) {
    notifyError(getErrorMessage(error, "评论发送失败"));
  } finally {
    commentBusy.value = false;
  }
}

async function handleDeleteComment(commentId: string) {
  if (commentBusy.value) return;
  commentBusy.value = true;
  try {
    await deleteTaskComment(commentId);
    await loadComments();
  } catch (error) {
    notifyError(getErrorMessage(error, "评论删除失败"));
  } finally {
    commentBusy.value = false;
  }
}

// ========== resolve 提交 ==========

/** TagUpdate 可改区编辑的是逗号分隔 tagFqn → 回映射 {tagFqn: "Confirmed"} */
const tagEditMap = computed<Record<string, string> | null>(() => {
  if (props.task?.type !== "TagUpdate") return null;
  return Object.fromEntries(
    newValue.value
      .split(",")
      .map((tag) => tag.trim())
      .filter(Boolean)
      .map((fqn) => [fqn, "Confirmed"])
  );
});

async function handleResolve() {
  const task = props.task;
  if (!task || submitting.value) return;
  submitting.value = true;
  formError.value = "";
  try {
    const body: {
      resolutionType: "Approved" | "Rejected";
      comment?: string;
      newValue?: string;
    } = {
      resolutionType: resolutionType.value,
    };
    if (comment.value.trim()) body.comment = comment.value.trim();
    if (resolutionType.value === "Approved" && newValue.value.trim()) {
      body.newValue = (tagEditMap.value ?? newValue.value.trim()) as string;
    }
    const resolved = await resolveTask(task.id, body);
    notifySuccess(
      resolutionType.value === "Approved"
        ? "已批准（应用矩阵已落实体，无副作用的类型仅记录）"
        : "已驳回"
    );
    emit("resolved", resolved);
    emit("update:open", false);
  } catch (error) {
    formError.value = getErrorMessage(error, "处理失败");
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    title="处理任务"
    size="lg"
    data-testid="task-resolve-dialog"
    @update:model-value="(value: boolean) => emit('update:open', value)"
  >
    <div v-if="task" class="space-y-4 py-2 text-sm" data-testid="task-resolve-form">
      <!-- 任务摘要 -->
      <div class="rounded-md border p-3">
        <div class="flex flex-wrap items-center gap-2">
          <Badge :variant="STATUS_VARIANTS[task.status] ?? 'secondary'">{{ task.status }}</Badge>
          <span class="font-medium">{{ task.displayName || task.name }}</span>
          <Badge variant="outline">{{ task.type }}</Badge>
          <Badge v-if="task.priority" variant="outline">{{ task.priority }}</Badge>
        </div>
        <div class="mt-1 text-xs text-muted-foreground">
          目标: {{ task.entityType }} / {{ task.entityFqn }}
          · 发起人 {{ task.createdBy }}
          <template v-if="task.assignees?.length">
            · 受派人 {{ task.assignees.map((a) => a.name || a.id).join("、") }}
          </template>
        </div>
        <p v-if="task.description" class="mt-2 text-xs text-muted-foreground">
          {{ task.description }}
        </p>
      </div>

      <!-- newValue 可改区（DescriptionUpdate / TagUpdate） -->
      <div v-if="task.type === 'DescriptionUpdate'">
        <label class="mb-1 block text-xs font-medium">建议描述（批准后写入实体）</label>
        <Textarea
          v-model="newValue"
          class="min-h-20"
          placeholder="留空则使用创建时建议值"
          data-testid="resolve-new-value-input"
        />
      </div>
      <div v-else-if="task.type === 'TagUpdate'">
        <label class="mb-1 block text-xs font-medium">建议标签（逗号分隔 tagFqn，批准后合并写入）</label>
        <Input v-model="newValue" placeholder="如 PII.Confidential" data-testid="resolve-new-value-input" />
      </div>

      <!-- resolutionType -->
      <div>
        <label class="mb-1 block text-xs font-medium">处理结论 *</label>
        <div class="flex items-center gap-2">
          <Button
            :variant="resolutionType === 'Approved' ? 'default' : 'outline'"
            size="sm"
            data-testid="resolution-approved"
            @click="resolutionType = 'Approved'"
          >
            批准（Approved）
          </Button>
          <Button
            :variant="resolutionType === 'Rejected' ? 'destructive' : 'outline'"
            size="sm"
            data-testid="resolution-rejected"
            @click="resolutionType = 'Rejected'"
          >
            驳回（Rejected）
          </Button>
        </div>
      </div>

      <div>
        <label class="mb-1 block text-xs font-medium">处理说明</label>
        <Input v-model="comment" placeholder="随 resolution 记录" data-testid="resolve-comment-input" />
      </div>

      <p v-if="formError" class="text-xs text-destructive" data-testid="task-resolve-error">
        {{ formError }}
      </p>

      <!-- 评论区 -->
      <div class="rounded-md border p-3" data-testid="task-comments">
        <div class="mb-2 text-xs font-medium">任务评论（{{ comments.length }}）</div>
        <div v-if="commentsLoading" class="text-xs text-muted-foreground">加载中…</div>
        <ul v-else-if="comments.length" class="space-y-2">
          <li
            v-for="item in comments"
            :key="item.id"
            class="flex items-start justify-between gap-2 rounded bg-muted/40 px-2 py-1.5"
          >
            <div class="min-w-0">
              <div class="text-xs font-medium">{{ item.createdBy }}</div>
              <div class="break-words text-xs text-muted-foreground">
                <MentionText :text="item.message" />
              </div>
            </div>
            <Button
              v-if="item.createdBy === currentUserId"
              variant="ghost"
              size="sm"
              class="h-6 px-2 text-xs"
              :data-testid="`delete-comment-${item.id}`"
              @click="handleDeleteComment(item.id)"
            >
              删除
            </Button>
          </li>
        </ul>
        <div v-else class="text-xs text-muted-foreground">暂无评论</div>
        <div class="mt-2 flex items-center gap-2">
          <Input
            v-model="newComment"
            placeholder="发表评论"
            data-testid="new-comment-input"
            @keyup.enter="handleAddComment"
          />
          <Button
            size="sm"
            :disabled="commentBusy || !newComment.trim()"
            data-testid="submit-comment"
            @click="handleAddComment"
          >
            发送
          </Button>
        </div>
      </div>
    </div>
    <template #footer>
      <Button variant="outline" :disabled="submitting" @click="emit('update:open', false)">
        取消
      </Button>
      <Button :disabled="submitting" data-testid="submit-resolve" @click="handleResolve">
        {{ resolutionType === "Approved" ? "批准" : "驳回" }}
      </Button>
    </template>
  </Modal>
</template>
