<script setup lang="ts">
/**
 * 详情页公告横幅（C10 余项 B1 尾巴，组 3）：拉取目标实体 active 公告叠层展示，
 * 发布人（createdBy = 当前用户）可就地删除。拉取失败静默（横幅不阻塞详情）；
 * `refreshKey` 由挂载方在发布成功后递增以触发重拉。
 */

import { Megaphone, X } from "@lucide/vue";
import { onMounted, ref, watch } from "vue";

import { Button } from "@/components";
import { useUserStore } from "@/framework/stores";
import { getErrorMessage, notifyError } from "@/framework/utils/feedback";
import {
  type Announcement,
  deleteAnnouncement,
  listAnnouncements,
} from "@/ontology/api/collaboration/announcements";

interface Props {
  entityLink: string;
  /** 发布成功后递增触发重拉 */
  refreshKey?: number;
}

const props = withDefaults(defineProps<Props>(), {
  refreshKey: 0,
});

const userStore = useUserStore();
const announcements = ref<Announcement[]>([]);

async function load() {
  try {
    announcements.value = await listAnnouncements({
      entityLink: props.entityLink,
      active: true,
    });
  } catch {
    // 静默降级：横幅不可用不阻塞详情主体
  }
}

async function remove(id: string) {
  try {
    await deleteAnnouncement(id);
    announcements.value = announcements.value.filter((item) => item.id !== id);
  } catch (error) {
    notifyError(getErrorMessage(error, "公告删除失败"));
  }
}

onMounted(load);
watch(
  () => props.refreshKey,
  () => void load()
);
</script>

<template>
  <div
    v-if="announcements.length"
    class="flex flex-col gap-2"
    data-testid="announcement-banner"
  >
    <div
      v-for="(item, index) in announcements"
      :key="item.id"
      class="flex items-start gap-2 rounded-lg border border-primary/30 bg-primary/5 px-3 py-2 text-sm"
      :data-testid="`announcement-item-${index}`"
    >
      <Megaphone class="mt-0.5 h-4 w-4 shrink-0 text-primary" />
      <div class="min-w-0 flex-1">
        <span class="font-medium">{{ item.displayName || item.name }}</span>
        <p
          v-if="item.description"
          class="mt-0.5 line-clamp-3 whitespace-pre-wrap text-xs text-muted-foreground"
        >
          {{ item.description }}
        </p>
      </div>
      <Button
        v-if="item.createdBy === (userStore.userInfo?.id ?? '')"
        variant="ghost"
        size="sm"
        :data-testid="`announcement-delete-${index}`"
        @click="remove(item.id)"
      >
        <X class="h-4 w-4" />
      </Button>
    </div>
  </div>
</template>
