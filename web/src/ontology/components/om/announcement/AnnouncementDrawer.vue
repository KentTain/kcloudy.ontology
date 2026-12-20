<script lang="ts" setup>
import {
  Loader2Icon,
  MessageSquarePlusIcon,
  RefreshCwIcon,
  SquarePenIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { type FeedThread, metadataClient } from "@/ontology/api/om";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import AnnouncementDialog from "./AnnouncementDialog.vue";
import {
  type AnnouncementEntityContext,
  announcementDetails,
  announcementEntityName,
  formatAnnouncementDateTime,
  formatAnnouncementRelativeTime,
  formatAnnouncementSchedule,
  getEntityFeedLink,
  isAnnouncementActive,
} from "./announcement-utils";

const props = withDefaults(
  defineProps<{
    canCreate?: boolean;
    canDelete?: boolean;
    canEdit?: boolean;
    entityDeleted?: boolean;
    entityFqn?: string;
    entityName?: string;
    entityType: string;
    open: boolean;
  }>(),
  {
    canCreate: true,
    canDelete: true,
    canEdit: true,
    entityDeleted: false,
    entityFqn: "",
    entityName: "",
  }
);

const emit = defineEmits<{
  "update:open": [open: boolean];
}>();

const messageBox = useMessageBox();
const dialogRef = ref<InstanceType<typeof AnnouncementDialog>>();
const announcements = ref<FeedThread[]>([]);
const loading = ref(false);
const loaded = ref(false);
const deletingThreadId = ref<string>();

const entityContext = computed<AnnouncementEntityContext | undefined>(() => {
  if (!props.entityFqn || !props.entityType) {
    return undefined;
  }

  return {
    deleted: props.entityDeleted,
    fqn: props.entityFqn,
    name: props.entityName,
    type: props.entityType,
  };
});
const selectedEntityName = computed(() => announcementEntityName(entityContext.value));
const canCreateAnnouncement = computed(() =>
  Boolean(entityContext.value && !props.entityDeleted && props.canCreate)
);
const normalizedAnnouncements = computed(() =>
  announcements.value.filter((thread) => thread.type === "Announcement")
);
const activeAnnouncements = computed(() =>
  normalizedAnnouncements.value.filter((thread) =>
    isAnnouncementActive(announcementDetails(thread))
  )
);
const inactiveAnnouncements = computed(() =>
  normalizedAnnouncements.value.filter(
    (thread) => !isAnnouncementActive(announcementDetails(thread))
  )
);

watch(
  () => [props.open, props.entityType, props.entityFqn] as const,
  ([open]) => {
    if (open) {
      void refreshAnnouncements();
    }
  },
  { immediate: true }
);

async function refreshAnnouncements() {
  const entity = entityContext.value;
  if (!props.open || !entity) {
    announcements.value = [];
    loaded.value = false;
    return;
  }

  loading.value = true;
  try {
    const response = await metadataClient.api.announcement.list({
      entityLink: getEntityFeedLink(entity.type, entity.fqn),
      limit: 100,
      type: "Announcement",
    });
    announcements.value = response.data ?? response.items ?? [];
    loaded.value = true;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "公告列表加载失败");
    announcements.value = [];
    loaded.value = true;
  } finally {
    loading.value = false;
  }
}

function handleOpenChange(open: boolean) {
  emit("update:open", open);
  if (!open) {
    announcements.value = [];
    loaded.value = false;
  }
}

function openCreateAnnouncement() {
  const entity = entityContext.value;
  if (!entity) {
    return;
  }
  if (!canCreateAnnouncement.value) {
    toast.error(props.entityDeleted ? "已删除实体不允许添加公告" : "当前用户没有添加公告权限");
    return;
  }

  dialogRef.value?.openCreateDialog(entity);
}

function openEditAnnouncement(thread: FeedThread) {
  const entity = entityContext.value;
  if (!entity) {
    return;
  }
  if (props.entityDeleted) {
    toast.error("已删除实体不允许编辑公告");
    return;
  }
  if (!props.canEdit) {
    toast.error("当前用户没有编辑公告权限");
    return;
  }

  dialogRef.value?.openEditDialog(entity, thread);
}

function openDeleteConfirm(thread: FeedThread) {
  if (props.entityDeleted) {
    toast.error("已删除实体不允许删除公告");
    return;
  }
  if (!props.canDelete) {
    toast.error("当前用户没有删除公告权限");
    return;
  }
  if (!thread.id) {
    toast.error("公告缺少 id，无法删除");
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }

      void deleteAnnouncement(thread).finally(done);
    },
    confirmText: "删除",
    content: `确定删除公告「${thread.message || "--"}」吗？删除后不可恢复。`,
    title: "确认删除",
    type: "warning",
  });
}

async function deleteAnnouncement(thread: FeedThread) {
  deletingThreadId.value = thread.id;
  try {
    await metadataClient.api.announcement.delete(thread.id);
    toast.success("公告已删除");
    await refreshAnnouncements();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除公告失败");
  } finally {
    deletingThreadId.value = undefined;
  }
}

function onDialogSaved() {
  void refreshAnnouncements();
}
</script>

<template>
  <Sheet :open="open" @update:open="handleOpenChange">
    <SheetContent class="w-full gap-0 p-0 data-[side=right]:sm:max-w-xl">
      <SheetHeader class="shrink-0 border-b px-6 py-5 pb-3">
        <div class="min-w-0 space-y-1">
          <SheetTitle>{{ selectedEntityName }}公告</SheetTitle>
          <SheetDescription class="mt-3 flex w-full items-end justify-between gap-2 truncate">
            <div class="flex items-center gap-4">
              <span>全部 <span class="font-medium">{{ normalizedAnnouncements.length }} 条</span></span>
              <span>有效 <span class="font-medium">{{ activeAnnouncements.length }} 条</span></span>
              <span>失效 <span class="font-medium">{{ inactiveAnnouncements.length }} 条</span></span>
            </div>
            <div class="flex items-center gap-2">
              <Button size="sm" type="button" :disabled="!canCreateAnnouncement || loading" @click="openCreateAnnouncement">
                <MessageSquarePlusIcon class="size-4" />
                添加公告
              </Button>
              <Button size="sm" type="button" variant="outline" :disabled="loading || !entityContext" @click="refreshAnnouncements">
                <RefreshCwIcon class="size-4" />
                刷新
              </Button>
            </div>
          </SheetDescription>
        </div>
      </SheetHeader>

      <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div class="flex flex-1 items-center justify-center text-sm text-muted-foreground" v-if="loading">
          <Loader2Icon class="mr-2 size-4 animate-spin" />
          正在加载公告
        </div>

        <div
          class="flex flex-1 items-center justify-center px-6 text-center text-sm text-muted-foreground"
          v-else-if="loaded && normalizedAnnouncements.length === 0">
          暂无公告
        </div>

        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5" v-else>
          <section class="space-y-3">
            <div class="rounded-md border border-dashed px-4 py-6 text-center text-sm text-muted-foreground" v-if="activeAnnouncements.length === 0">
              暂无有效公告
            </div>

            <article class="rounded-md bg-muted px-4 py-4" v-for="thread in activeAnnouncements" :key="thread.id">
              <div class="flex gap-3">
                <div class="pt-2">
                  <span class="block size-2.5 rounded-full border-2 border-primary bg-background" />
                </div>

                <div class="min-w-0 flex-1">
                  <div class="flex min-w-0 items-start justify-between gap-3">
                    <div class="min-w-0 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm leading-6 text-muted-foreground">
                      <span class="font-semibold text-foreground">{{ thread.createdBy || "--" }}</span>
                      <span>发布公告</span>
                      <span>•</span>
                      <span :title="formatAnnouncementDateTime(thread.threadTs ?? thread.updatedAt)">
                        {{ formatAnnouncementRelativeTime(thread.threadTs ?? thread.updatedAt) }}
                      </span>
                      <Badge class="h-6 rounded-lg px-2 leading-5">有效</Badge>
                    </div>

                    <div class="flex shrink-0 items-center gap-1">
                      <Button
                        class="hover:bg-white"
                        size="icon-sm"
                        type="button"
                        variant="ghost"
                        :aria-label="`编辑公告 ${thread.message}`"
                        :disabled="!canEdit || entityDeleted || deletingThreadId === thread.id"
                        @click="openEditAnnouncement(thread)">
                        <SquarePenIcon class="size-4" />
                      </Button>
                      <Button
                        class="hover:bg-white"
                        size="icon-sm"
                        type="button"
                        variant="ghost"
                        :aria-label="`删除公告 ${thread.message}`"
                        :disabled="!canDelete || entityDeleted || deletingThreadId === thread.id"
                        @click="openDeleteConfirm(thread)">
                        <Loader2Icon class="size-4 animate-spin" v-if="deletingThreadId === thread.id" />
                        <Trash2Icon class="size-4 text-destructive" v-else />
                      </Button>
                    </div>
                  </div>

                  <p class="mt-1 wrap-break-word text-[13px] leading-6 text-muted-foreground">
                    生效时间 {{ formatAnnouncementSchedule(announcementDetails(thread)) }}
                  </p>

                  <h4 class="mt-2 wrap-break-word text-sm font-semibold leading-6 text-foreground">{{ thread.message }}</h4>
                  <p class="mt-2 whitespace-pre-wrap wrap-break-word text-sm text-foreground">{{ announcementDetails(thread)?.description || "--" }}</p>
                </div>
              </div>
            </article>
          </section>

          <section class="mt-5 space-y-3">
            <div class="rounded-md border border-dashed px-4 py-6 text-center text-sm text-muted-foreground" v-if="inactiveAnnouncements.length === 0">
              暂无已失效公告
            </div>

            <article class="rounded-md bg-muted px-4 py-4" v-for="thread in inactiveAnnouncements" :key="thread.id">
              <div class="flex gap-3">
                <div class="pt-2">
                  <span class="block size-2.5 rounded-full border-2 border-muted-foreground/50 bg-background" />
                </div>

                <div class="min-w-0 flex-1">
                  <div class="flex min-w-0 items-start justify-between gap-3">
                    <div class="min-w-0 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm leading-6 text-muted-foreground">
                      <span class="font-semibold text-foreground">{{ thread.createdBy || "--" }}</span>
                      <span>发布公告</span>
                      <span>•</span>
                      <span :title="formatAnnouncementDateTime(thread.threadTs ?? thread.updatedAt)">
                        {{ formatAnnouncementRelativeTime(thread.threadTs ?? thread.updatedAt) }}
                      </span>
                      <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary">已失效</Badge>
                    </div>

                    <div class="flex shrink-0 items-center gap-1">
                      <Button
                        class="hover:bg-white"
                        size="icon-sm"
                        type="button"
                        variant="ghost"
                        :aria-label="`编辑公告 ${thread.message}`"
                        :disabled="!canEdit || entityDeleted || deletingThreadId === thread.id"
                        @click="openEditAnnouncement(thread)">
                        <SquarePenIcon class="size-4" />
                      </Button>
                      <Button
                        class="hover:bg-white"
                        size="icon-sm"
                        type="button"
                        variant="ghost"
                        :aria-label="`删除公告 ${thread.message}`"
                        :disabled="!canDelete || entityDeleted || deletingThreadId === thread.id"
                        @click="openDeleteConfirm(thread)">
                        <Loader2Icon class="size-4 animate-spin" v-if="deletingThreadId === thread.id" />
                        <Trash2Icon class="size-4 text-destructive" v-else />
                      </Button>
                    </div>
                  </div>

                  <p class="mt-1 wrap-break-word text-[13px] leading-6 text-muted-foreground">
                    生效时间 {{ formatAnnouncementSchedule(announcementDetails(thread)) }}
                  </p>

                  <h4 class="mt-2 wrap-break-word text-sm font-semibold leading-6 text-foreground">{{ thread.message }}</h4>
                  <p class="mt-2 whitespace-pre-wrap wrap-break-word text-sm text-foreground">{{ announcementDetails(thread)?.description || "--" }}</p>
                </div>
              </div>
            </article>
          </section>
        </div>
      </div>

      <AnnouncementDialog ref="dialogRef" @saved="onDialogSaved" />
    </SheetContent>
  </Sheet>
</template>
