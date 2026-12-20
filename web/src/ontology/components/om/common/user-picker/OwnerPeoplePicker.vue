<script lang="ts" setup>
/**
 * OM 所有者 ↔ iam 选人弹窗适配（连接库编辑弹窗族）
 *
 * v-model 是 OM EntityReferenceOption[]（owners 引用，id 即 iam 用户 ID，
 * ownership_service.my_data 按 owner.id 聚合）；单击触发器直接弹
 * PeopleSelectDialog 组织树选人（无下拉 Popover 中转，CR-20261121-01 口径）。
 * 旧 UserPicker 走未迁移的 metadata members 域（metadataClient.api.members
 * 为 undefined），弃用。
 */
import { ChevronDownIcon, XIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";

import { Badge, PeopleSelectDialog } from "@/components";
import { fetchUserDetails } from "@/components/common/feedback/people-select/service";
import type { UserItem } from "@/components/common/feedback/people-select/types";
import { cn } from "@/lib/utils";

import type { EntityReferenceOption } from "./entity-reference-option";

const props = withDefaults(
  defineProps<{
    disabled?: boolean;
    /** 溢出折叠阈值 */
    maxTagCount?: number;
    modelValue?: EntityReferenceOption[];
    multiple?: boolean;
    placeholder?: string;
  }>(),
  {
    disabled: false,
    maxTagCount: 3,
    modelValue: undefined,
    multiple: true,
    placeholder: "选择所有者",
  }
);

const emit = defineEmits<{
  "update:modelValue": [value: EntityReferenceOption[]];
}>();

const dialogOpen = ref(false);
/** 已选人员详情缓存（昵称回显 + confirm 回退映射） */
const userDetails = ref<Map<string, UserItem>>(new Map());

const selectedOptions = computed(() => props.modelValue ?? []);
const selectedIds = computed(() =>
  selectedOptions.value.map((option) => option.value || option.reference.id || "").filter(Boolean)
);
const displayOptions = computed(() => selectedOptions.value.slice(0, props.maxTagCount));
const hiddenCount = computed(() => Math.max(0, selectedOptions.value.length - props.maxTagCount));

// 选项缺详情（实体 owners 直接回显）时拉昵称
watch(
  () => selectedIds.value,
  async (ids) => {
    for (const id of ids) {
      if (userDetails.value.has(id)) {
        continue;
      }
      const user = await fetchUserDetails(id);
      if (user) {
        userDetails.value.set(id, user);
      }
    }
  },
  { immediate: true }
);

function optionLabel(option: EntityReferenceOption) {
  const user = userDetails.value.get(option.value);
  return user?.nickname || user?.username || option.label || option.value;
}

function optionFromUser(user: { id: string; username: string; nickname?: string | null }) {
  const reference = {
    displayName: user.nickname || undefined,
    id: user.id,
    name: user.username,
    type: "user",
  };
  return {
    label: user.nickname || user.username || "未命名用户",
    reference,
    value: user.id,
  };
}

async function handleChange(
  ids: string[],
  users: Array<{ id: string; username: string; nickname?: string | null }>
) {
  for (const user of users) {
    userDetails.value.set(user.id, user as UserItem);
  }
  const byId = new Map(users.map((user) => [user.id, user]));
  // 未在本轮回调中的已选项（弹窗内未触碰的预选项）保持原引用
  const previous = new Map(
    selectedOptions.value.filter((option) => option.value).map((option) => [option.value, option])
  );
  // 弹窗 confirm 的 users 可为空（仅勾选树上预选人员等流），逐个兜底拉详情，
  // 保 owners 引用含 name/displayName（概览与树显示依赖）
  const options: EntityReferenceOption[] = [];
  for (const id of ids) {
    const user =
      byId.get(id) ?? userDetails.value.get(id) ?? (await fetchUserDetails(id)) ?? undefined;
    if (user) {
      userDetails.value.set(id, user as UserItem);
      options.push(optionFromUser(user));
    } else {
      options.push(
        previous.get(id) ?? {
          label: id,
          reference: { id, type: "user" },
          value: id,
        }
      );
    }
  }
  emit("update:modelValue", options);
}

function removeOwner(id: string) {
  if (props.disabled) {
    return;
  }
  userDetails.value.delete(id);
  emit(
    "update:modelValue",
    selectedOptions.value.filter((option) => option.value !== id)
  );
}

function clearAll() {
  if (props.disabled) {
    return;
  }
  userDetails.value.clear();
  emit("update:modelValue", []);
}
</script>

<template>
  <button
    type="button"
    :disabled="disabled"
    :class="cn(
      'flex items-center gap-2 w-full min-h-10 px-3 py-2 text-left text-sm',
      'border rounded-md bg-background',
      'hover:border-primary/50 focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2',
      'disabled:cursor-not-allowed disabled:opacity-50',
      selectedOptions.length === 0 && 'text-muted-foreground'
    )"
    @click="dialogOpen = true"
  >
    <!-- 已选人员标签 -->
    <template v-if="selectedOptions.length > 0">
      <div class="flex flex-wrap gap-1 flex-1">
        <Badge
          v-for="option in displayOptions"
          :key="option.value"
          variant="secondary"
          class="gap-1 pr-1"
        >
          <span class="max-w-[100px] truncate">{{ optionLabel(option) }}</span>
          <button
            type="button"
            class="ml-0.5 hover:bg-muted-foreground/20 rounded-sm"
            @click.stop="removeOwner(option.value)"
          >
            <XIcon class="h-3 w-3" />
          </button>
        </Badge>
        <Badge
          v-if="hiddenCount > 0"
          variant="secondary"
          class="cursor-pointer"
          @click.stop="dialogOpen = true"
        >
          +{{ hiddenCount }}
        </Badge>
      </div>
      <button
        type="button"
        class="p-1 hover:bg-muted rounded"
        @click.stop="clearAll"
      >
        <XIcon class="h-4 w-4 text-muted-foreground" />
      </button>
    </template>
    <template v-else>
      <span class="flex-1">{{ placeholder }}</span>
    </template>
    <ChevronDownIcon class="h-4 w-4 text-muted-foreground shrink-0" />
  </button>

  <PeopleSelectDialog
    v-model:open="dialogOpen"
    :model-value="selectedIds"
    :multiple="multiple"
    title="选择所有者"
    @confirm="handleChange"
  />
</template>
