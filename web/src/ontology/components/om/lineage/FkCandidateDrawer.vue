<script lang="ts" setup>
import { Loader2Icon, Trash2Icon, XIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Badge, Button, Checkbox, Input } from "@/components";
import {
  Drawer,
  DrawerContent,
  DrawerDescription,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer";
import { useUserStore } from "@/framework/stores";
import type { FkCandidateItem } from "@/ontology/api/om";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";

const props = defineProps<{ open: boolean }>();
const emit = defineEmits<{
  confirmed: [];
  "update:open": [value: boolean];
}>();

const store = useMetadataLineageStore();
const iam = useUserStore();

const serviceInput = ref("");
const checkedKeys = ref<Set<string>>(new Set());

const canWrite = computed(() => iam.hasPermission("ontology:lineage:write"));
const candidates = computed(() => store.fkCandidates?.candidates ?? []);
const summary = computed(() => store.fkCandidates?.summary ?? { invalid: 0, linked: 0, new: 0 });
const checkable = computed(() => candidates.value.filter((item) => item.status !== "invalid"));
const checkedCount = computed(
  () => checkable.value.filter((item) => checkedKeys.value.has(item.key)).length
);

const statusBadgeVariant: Record<FkCandidateItem["status"], "default" | "destructive" | "outline"> =
  {
    invalid: "destructive",
    linked: "outline",
    new: "default",
  };
const statusLabel: Record<FkCandidateItem["status"], string> = {
  invalid: "无效",
  linked: "已建边",
  new: "待确认",
};

function toggleChecked(item: FkCandidateItem, value: boolean | "indeterminate") {
  if (value === true) {
    checkedKeys.value.add(item.key);
  } else {
    checkedKeys.value.delete(item.key);
  }
}

function toggleAll(value: boolean | "indeterminate") {
  checkedKeys.value = new Set(value ? checkable.value.map((item) => item.key) : []);
}

async function load() {
  await store.fetchFkCandidates(serviceInput.value.trim() || undefined);
  checkedKeys.value = new Set(
    candidates.value.filter((item) => item.status === "new").map((item) => item.key)
  );
}

async function confirmChecked() {
  const payload = checkable.value
    .filter((item) => checkedKeys.value.has(item.key))
    .map((item) => ({ fromFqn: item.from.fqn, toFqn: item.to.fqn }));
  const response = await store.confirmFkCandidates(payload);
  if (!response) {
    return;
  }
  for (const result of response.results) {
    if (result.result === "created") {
      toast.success(`已创建血缘：${result.key}`);
    } else if (result.result === "merged") {
      toast.info(`已合并既有边：${result.key}`);
    } else {
      toast.error(`确认失败：${result.key}${result.detail ? `（${result.detail}）` : ""}`);
    }
  }
  toast.success(
    `确认完成：新建 ${response.summary.created} / 合并 ${response.summary.merged} / 失败 ${response.summary.error}`
  );
  emit("confirmed");
  await load();
}

async function removeDerived() {
  if (!globalThis.confirm(`将清理当前范围内外键派生的血缘边（手工边不受影响），确定清理吗？`)) {
    return;
  }
  const removed = await store.removeFkEdges(serviceInput.value.trim() || undefined);
  toast.success(`已清理 ${removed} 条外键派生边`);
  emit("confirmed");
  await load();
}

watch(
  () => props.open,
  (isOpen) => {
    if (!isOpen) {
      return;
    }
    serviceInput.value = store.entityFqn ? `${store.entityFqn.split(".")[0]}` : "";
    void load();
  },
  { immediate: true }
);

function close() {
  emit("update:open", false);
}
</script>

<template>
  <Drawer direction="right" :open="props.open" @update:open="emit('update:open', $event)" :should-scale-background="false">
    <DrawerContent
      class="h-screen data-[vaul-drawer-direction=right]:w-170 data-[vaul-drawer-direction=right]:max-w-[92vw] data-[vaul-drawer-direction=right]:sm:max-w-170">
      <DrawerHeader class="flex-row items-start justify-between border-b">
        <div>
          <DrawerTitle>外键候选血缘</DrawerTitle>
          <DrawerDescription>
            从表外键约束派生候选血缘，勾选确认后入库（服务端复核列对，防篡改）。外键为参照完整性约束而非数据流，派生边带 fkConstraint 标注，可随时一键清理。
          </DrawerDescription>
        </div>
        <Button size="icon" type="button" variant="ghost" @click="close">
          <XIcon class="size-4" />
        </Button>
      </DrawerHeader>

      <div class="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden px-4 py-3">
        <div class="flex items-center gap-2">
          <Input
            v-model="serviceInput"
            class="flex-1"
            data-testid="fk-candidate-service"
            placeholder="服务名前缀过滤（空 = 全部服务）"
            @keydown.enter="load" />
          <Button data-testid="fk-candidate-load" :disabled="store.fkCandidatesLoading" size="sm" type="button" variant="outline" @click="load">
            <Loader2Icon class="size-4 animate-spin" v-if="store.fkCandidatesLoading" />
            加载候选
          </Button>
        </div>

        <div class="flex items-center gap-2 text-xs text-muted-foreground">
          <Badge data-testid="fk-summary-new" variant="default">待确认 {{ summary.new }}</Badge>
          <Badge data-testid="fk-summary-linked" variant="outline">已建边 {{ summary.linked }}</Badge>
          <Badge data-testid="fk-summary-invalid" variant="destructive">无效 {{ summary.invalid }}</Badge>
        </div>

        <div v-if="candidates.length > 0" class="flex items-center gap-2">
          <Checkbox
            id="fk-candidate-check-all"
            data-testid="fk-candidate-check-all"
            :model-value="checkedCount > 0 && checkedCount === checkable.length"
            @update:model-value="toggleAll" />
          <label class="text-xs text-muted-foreground" for="fk-candidate-check-all">
            全选可确认项（{{ checkedCount }}/{{ checkable.length }}）
          </label>
        </div>

        <div class="min-h-0 flex-1 space-y-2 overflow-y-auto" data-testid="fk-candidate-list">
          <div
            v-for="item in candidates"
            :key="item.key"
            class="flex items-start gap-2 rounded-md border p-3"
            :data-testid="`fk-candidate-${item.status}`">
            <Checkbox
              v-if="item.status !== 'invalid'"
              class="mt-0.5"
              :data-testid="`fk-candidate-check-${item.key}`"
              :model-value="checkedKeys.has(item.key)"
              @update:model-value="(value) => toggleChecked(item, value)" />
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2">
                <Badge :variant="statusBadgeVariant[item.status]">{{ statusLabel[item.status] }}</Badge>
                <span class="truncate text-sm font-medium" :title="item.from.fqn">{{ item.from.name }}</span>
                <span class="text-muted-foreground">→</span>
                <span class="truncate text-sm font-medium" :title="item.to.fqn">{{ item.to.name }}</span>
              </div>
              <p class="mt-1 truncate text-xs text-muted-foreground" :title="`${item.constraintColumns.join(', ')} → ${item.referredColumns.join(', ')}`">
                {{ item.constraintColumns.length }} 列引用：{{ item.constraintColumns.join(", ") }} → {{ item.referredColumns.join(", ") }}
              </p>
              <p v-if="item.reason" class="mt-1 text-xs text-destructive">{{ item.reason }}</p>
            </div>
          </div>
          <p v-if="!store.fkCandidatesLoading && candidates.length === 0" class="py-8 text-center text-sm text-muted-foreground">
            未发现外键候选（采集的表需含 tableConstraints 外键约束）
          </p>
        </div>

        <div v-if="canWrite" class="flex items-center justify-between border-t pt-3">
          <Button
            data-testid="fk-candidate-remove"
            :disabled="store.fkConfirming || summary.new + summary.linked === 0"
            size="sm"
            type="button"
            variant="outline"
            @click="removeDerived">
            <Trash2Icon class="size-4" />
            清理派生边
          </Button>
          <Button
            data-testid="fk-candidate-confirm"
            :disabled="store.fkConfirming || checkedCount === 0"
            size="sm"
            type="button"
            @click="confirmChecked">
            <Loader2Icon class="size-4 animate-spin" v-if="store.fkConfirming" />
            确认选中（{{ checkedCount }}）
          </Button>
        </div>
      </div>
    </DrawerContent>
  </Drawer>
</template>
