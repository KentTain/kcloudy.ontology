<script lang="ts" setup>
import { Loader2Icon, PencilIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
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
import { metadataClient, type TestCaseResolutionStatus } from "@/ontology/api/om";
import { getEntityName } from "./incident-manager-utils";

const props = defineProps<{
  disabled?: boolean;
  incident: TestCaseResolutionStatus;
}>();

const emit = defineEmits<{
  updated: [incident: TestCaseResolutionStatus];
}>();

const dialogOpen = ref(false);
const loading = ref(false);
const assigneeName = ref("");
const currentAssigneeName = computed(() =>
  getEntityName(props.incident.testCaseResolutionStatusDetails?.assignee)
);

watch(dialogOpen, (value) => {
  if (value) {
    assigneeName.value = currentAssigneeName.value === "--" ? "" : currentAssigneeName.value;
  }
});

async function submitAssignee() {
  const name = assigneeName.value.trim();
  if (!name) {
    toast.error("请输入受理人");
    return;
  }

  const testCaseReference = props.incident.testCaseReference?.fullyQualifiedName;
  if (!testCaseReference) {
    toast.error("问题缺少检查项路径，无法分派");
    return;
  }

  loading.value = true;
  try {
    const updated = await metadataClient.api.incidentManager.postTestCaseIncidentStatus({
      severity: props.incident.severity,
      testCaseReference,
      testCaseResolutionStatusDetails: {
        assignee: {
          displayName: name,
          fullyQualifiedName: name,
          id: name,
          name,
          type: "user",
        },
      },
      testCaseResolutionStatusType: "Assigned",
    });
    emit("updated", updated);
    dialogOpen.value = false;
    toast.success("受理人已更新");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "受理人更新失败");
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="flex min-w-0 items-center gap-2">
    <span :class="['min-w-0 truncate text-sm', currentAssigneeName ? 'text-foreground' : 'text-muted-foreground']">
      {{ currentAssigneeName || "--" }}
    </span>
    <Button aria-label="编辑受理人" class="size-7 shrink-0 p-0" type="button" variant="ghost" :disabled="disabled || loading" @click="dialogOpen = true">
      <Loader2Icon class="size-3.5 animate-spin" v-if="loading" />
      <PencilIcon class="size-3.5" v-else />
    </Button>
  </div>

  <Dialog v-model:open="dialogOpen">
    <DialogContent class="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>更新受理人</DialogTitle>
        <DialogDescription>分派后问题状态会更新为“已分派”。</DialogDescription>
      </DialogHeader>
      <div class="space-y-2">
        <Label for="incident-assignee">受理人</Label>
        <Input id="incident-assignee" placeholder="输入用户名或团队名" v-model="assigneeName" />
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" :disabled="loading" @click="dialogOpen = false">取消</Button>
        <Button type="button" :disabled="loading" @click="submitAssignee">
          <Loader2Icon class="size-4 animate-spin" v-if="loading" />
          保存
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
