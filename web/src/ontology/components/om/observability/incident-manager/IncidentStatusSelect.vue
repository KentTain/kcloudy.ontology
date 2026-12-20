<script lang="ts" setup>
import { Loader2Icon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Select } from "@/components";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  metadataClient,
  type TestCaseFailureReasonType,
  type TestCaseResolutionStatus,
  type TestCaseResolutionStatusType,
} from "@/ontology/api/om";
import {
  canTransitionTo,
  failureReasonOptions,
  getFailureReasonLabel,
  incidentStatusOptions,
  statusTransitions,
} from "./incident-manager-utils";

const props = defineProps<{
  disabled?: boolean;
  incident: TestCaseResolutionStatus;
}>();

const emit = defineEmits<{
  updated: [incident: TestCaseResolutionStatus];
}>();

const loading = ref(false);
const assignOpen = ref(false);
const resolveOpen = ref(false);
const pendingStatus = ref<TestCaseResolutionStatusType>();
const assigneeName = ref("");
const resolveReason = ref<TestCaseFailureReasonType | "">("");
const resolveComment = ref("");

const currentStatus = computed(() => props.incident.testCaseResolutionStatusType);
const statusOptions = computed(() => {
  const allowed = new Set([currentStatus.value, ...statusTransitions[currentStatus.value]]);
  return incidentStatusOptions.filter((option) => allowed.has(option.value));
});

watch(assignOpen, (value) => {
  if (value) {
    const assignee =
      props.incident.testCaseResolutionStatusDetails?.assignee?.displayName ||
      props.incident.testCaseResolutionStatusDetails?.assignee?.name ||
      "";
    assigneeName.value = assignee;
  }
});

watch(resolveOpen, (value) => {
  if (value) {
    resolveReason.value =
      props.incident.testCaseResolutionStatusDetails?.testCaseFailureReason ?? "";
    resolveComment.value =
      props.incident.testCaseResolutionStatusDetails?.testCaseFailureComment ?? "";
  }
});

async function onStatusChange(value: string | number | null) {
  const nextStatus = value as TestCaseResolutionStatusType;
  if (!nextStatus || props.disabled || loading.value || nextStatus === currentStatus.value) {
    return;
  }

  if (!canTransitionTo(currentStatus.value, nextStatus)) {
    toast.error("当前状态不支持该流转");
    return;
  }

  pendingStatus.value = nextStatus;

  if (nextStatus === "Assigned") {
    assignOpen.value = true;
    return;
  }
  if (nextStatus === "Resolved") {
    resolveOpen.value = true;
    return;
  }

  await submitStatus(nextStatus);
}

async function submitAssigned() {
  const name = assigneeName.value.trim();
  if (!name) {
    toast.error("请输入受理人");
    return;
  }

  await submitStatus("Assigned", {
    assignee: {
      displayName: name,
      fullyQualifiedName: name,
      id: name,
      name,
      type: "user",
    },
  });
  assignOpen.value = false;
}

async function submitResolved() {
  await submitStatus("Resolved", {
    testCaseFailureComment: resolveComment.value.trim(),
    testCaseFailureReason: resolveReason.value || undefined,
  });
  resolveOpen.value = false;
}

async function submitStatus(
  status: TestCaseResolutionStatusType,
  details?: NonNullable<TestCaseResolutionStatus["testCaseResolutionStatusDetails"]>
) {
  const testCaseReference = props.incident.testCaseReference?.fullyQualifiedName;
  if (!testCaseReference) {
    toast.error("问题缺少检查项路径，无法更新状态");
    return;
  }

  loading.value = true;
  try {
    const updated = await metadataClient.api.incidentManager.postTestCaseIncidentStatus({
      severity: props.incident.severity,
      testCaseReference,
      testCaseResolutionStatusDetails: details,
      testCaseResolutionStatusType: status,
    });
    emit("updated", updated);
    toast.success("问题状态已更新");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "问题状态更新失败");
  } finally {
    loading.value = false;
    pendingStatus.value = undefined;
  }
}
</script>

<template>
  <div class="flex min-w-0 items-center gap-2">
    <Select
      class="w-32"
      placeholder="状态"
      trigger-class="h-8 w-32"
      :disabled="disabled || loading || statusOptions.length <= 1"
      :model-value="currentStatus"
      :options="statusOptions"
      :searchable="false"
      @update:model-value="onStatusChange" />
    <Loader2Icon class="size-4 shrink-0 animate-spin text-muted-foreground" v-if="loading" />
  </div>

  <Dialog v-model:open="assignOpen">
    <DialogContent class="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>分派问题</DialogTitle>
        <DialogDescription>分派问题需要填写一个受理人。</DialogDescription>
      </DialogHeader>
      <div class="space-y-2">
        <Label for="incident-status-assignee">受理人</Label>
        <Input id="incident-status-assignee" placeholder="输入用户名或团队名" v-model="assigneeName" />
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" :disabled="loading" @click="assignOpen = false">取消</Button>
        <Button type="button" :disabled="loading" @click="submitAssigned">
          <Loader2Icon class="size-4 animate-spin" v-if="loading" />
          分派
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>

  <Dialog v-model:open="resolveOpen">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>解决问题</DialogTitle>
        <DialogDescription>记录解决原因和说明后，问题会流转为“已解决”。</DialogDescription>
      </DialogHeader>
      <div class="space-y-4">
        <div class="space-y-2">
          <Label>解决原因</Label>
          <Select
            placeholder="选择解决原因"
            trigger-class="w-full"
            v-model="resolveReason"
            :options="[{ label: '不选择原因', value: '' }, ...failureReasonOptions]"
            :searchable="false">
            <template #trigger>
              <span class="text-sm font-normal">{{ getFailureReasonLabel(resolveReason) }}</span>
            </template>
          </Select>
        </div>
        <div class="space-y-2">
          <Label for="incident-resolve-comment">处理说明</Label>
          <Textarea class="min-h-24" id="incident-resolve-comment" placeholder="补充处理说明" v-model="resolveComment" />
        </div>
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" :disabled="loading" @click="resolveOpen = false">取消</Button>
        <Button type="button" :disabled="loading" @click="submitResolved">
          <Loader2Icon class="size-4 animate-spin" v-if="loading" />
          解决
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
