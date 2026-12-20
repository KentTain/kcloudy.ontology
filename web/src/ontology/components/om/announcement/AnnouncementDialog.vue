<script lang="ts" setup>
import { parseDate } from "@internationalized/date";
import { toTypedSchema } from "@vee-validate/zod";
import { CalendarDaysIcon, Loader2Icon } from "lucide-vue-next";
import type { DateValue } from "reka-ui";
import { useForm } from "vee-validate";
import { computed, ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Textarea } from "@/components/ui/textarea";
import { type AnnouncementDetails, type FeedThread, metadataClient } from "@/ontology/api/om";
import {
  type AnnouncementEntityContext,
  announcementDetails,
  announcementEntityName,
  dateInputFromTimestamp,
  getEntityFeedLink,
} from "./announcement-utils";

interface AnnouncementFormValues {
  description: string;
  endDate: string;
  startDate: string;
  title: string;
}

const emit = defineEmits<{
  saved: [thread: FeedThread];
}>();

const open = ref(false);
const saveLoading = ref(false);
const currentEntity = ref<AnnouncementEntityContext>();
const editingThread = ref<FeedThread>();
const startCalendarOpen = ref(false);
const endCalendarOpen = ref(false);

const formSchema = toTypedSchema(
  z
    .object({
      description: z.string().max(4000, "描述不能超过4000个字符").optional(),
      endDate: z.string().trim().min(1, "请选择结束日期"),
      startDate: z.string().trim().min(1, "请选择开始日期"),
      title: z
        .string()
        .trim()
        .min(5, "标题长度需要在5到124个字符之间")
        .max(124, "标题长度需要在5到124个字符之间"),
    })
    .superRefine((values, context) => {
      const startTime = startOfDateInput(values.startDate);
      const endTime = endOfDateInput(values.endDate);

      if (!startTime) {
        context.addIssue({
          code: "custom",
          message: "开始日期无效",
          path: ["startDate"],
        });
      }
      if (!endTime) {
        context.addIssue({
          code: "custom",
          message: "结束日期无效",
          path: ["endDate"],
        });
      }
      if (startTime && endTime && startTime >= endTime) {
        context.addIssue({
          code: "custom",
          message: "开始时间必须早于结束时间",
          path: ["endDate"],
        });
      }
    })
);

const { handleSubmit, resetForm, setFieldValue, values } = useForm<AnnouncementFormValues>({
  initialValues: defaultValues(),
  validationSchema: formSchema,
});

const isEdit = computed(() => Boolean(editingThread.value));
const title = computed(() => (isEdit.value ? "编辑公告" : "添加公告"));
const entityName = computed(() => announcementEntityName(currentEntity.value));
const startDateValue = computed(() => dateStringToValue(values.startDate));
const endDateValue = computed(() => dateStringToValue(values.endDate));

const onSubmit = handleSubmit(async (formValues) => {
  if (saveLoading.value) {
    return;
  }

  const entity = currentEntity.value;
  if (!entity?.fqn || !entity.type) {
    toast.error("实体信息不完整，无法保存公告");
    return;
  }

  const announcement = valuesToAnnouncement(formValues);
  if (!announcement) {
    toast.error("公告时间无效");
    return;
  }

  saveLoading.value = true;
  try {
    const saved = editingThread.value
      ? await metadataClient.api.announcement.update(editingThread.value, {
          announcement,
          message: formValues.title.trim(),
        })
      : await metadataClient.api.announcement.create({
          about: getEntityFeedLink(entity.type, entity.fqn),
          announcementDetails: announcement,
          message: formValues.title.trim(),
          type: "Announcement",
        });

    toast.success(isEdit.value ? "公告已更新" : "公告已创建");
    emit("saved", saved);
    closeDialog({ force: true });
  } catch (error) {
    toast.error(
      error instanceof Error ? error.message : isEdit.value ? "更新公告失败" : "创建公告失败"
    );
  } finally {
    saveLoading.value = false;
  }
});

function valuesToAnnouncement(values: AnnouncementFormValues): AnnouncementDetails | undefined {
  const startTime = startOfDateInput(values.startDate);
  const endTime = endOfDateInput(values.endDate);
  if (!startTime || !endTime) {
    return undefined;
  }

  return {
    description: values.description.trim() || undefined,
    endTime,
    startTime,
  };
}

function defaultValues(): AnnouncementFormValues {
  return {
    description: "",
    endDate: "",
    startDate: "",
    title: "",
  };
}

function valuesFromThread(thread: FeedThread): AnnouncementFormValues {
  const announcement = announcementDetails(thread);

  return {
    description: announcement?.description ?? "",
    endDate: dateInputFromTimestamp(announcement?.endTime),
    startDate: dateInputFromTimestamp(announcement?.startTime),
    title: thread.message ?? "",
  };
}

function startOfDateInput(date: string) {
  const parsed = new Date(`${date}T00:00:00`);
  return Number.isNaN(parsed.getTime()) ? undefined : parsed.getTime();
}

function endOfDateInput(date: string) {
  const parsed = new Date(`${date}T23:59:59`);
  return Number.isNaN(parsed.getTime()) ? undefined : parsed.getTime();
}

function dateStringToValue(value?: string) {
  try {
    return value ? parseDate(value) : undefined;
  } catch {
    return undefined;
  }
}

function updateStartDate(value: DateValue | undefined) {
  if (!value) {
    return;
  }

  setFieldValue("startDate", value.toString());
  startCalendarOpen.value = false;
}

function updateEndDate(value: DateValue | undefined) {
  if (!value) {
    return;
  }

  setFieldValue("endDate", value.toString());
  endCalendarOpen.value = false;
}

function openCreateDialog(entity: AnnouncementEntityContext) {
  currentEntity.value = entity;
  editingThread.value = undefined;
  resetForm({ values: defaultValues() });
  open.value = true;
}

function openEditDialog(entity: AnnouncementEntityContext, thread: FeedThread) {
  currentEntity.value = entity;
  editingThread.value = thread;
  resetForm({ values: valuesFromThread(thread) });
  open.value = true;
}

function closeDialog(options: { force?: boolean } = {}) {
  handleOpenChange(false, options);
}

function handleOpenChange(value: boolean, options: { force?: boolean } = {}) {
  if (!value && saveLoading.value && !options.force) {
    return;
  }

  open.value = value;
  if (!value) {
    currentEntity.value = undefined;
    editingThread.value = undefined;
    resetForm({ values: defaultValues() });
  }
}

defineExpose({
  openCreateDialog,
  openEditDialog,
});
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-2xl flex-col gap-0 p-0 sm:max-w-2xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>
          {{ isEdit ? `更新「${entityName}」的公告内容和生效时间。` : `为「${entityName}」创建公告。` }}
        </DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="announcement-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <FormField name="title" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>标题</span>
                </FormLabel>
                <FormControl>
                  <Input v-bind="componentField" placeholder="输入 5 到 124 个字符的公告标题" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <div class="grid items-start gap-4 md:grid-cols-2">
              <FormField name="startDate" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>开始日期</span>
                  </FormLabel>
                  <FormControl>
                    <Popover v-model:open="startCalendarOpen">
                      <PopoverTrigger as-child>
                        <Button class="w-full justify-start font-normal" type="button" variant="outline" :disabled="saveLoading">
                          <CalendarDaysIcon class="size-4 text-muted-foreground" />
                          {{ values.startDate || "选择开始日期" }}
                        </Button>
                      </PopoverTrigger>
                      <PopoverContent align="start" class="z-51 w-auto p-0">
                        <Calendar
                          layout="month-and-year"
                          locale="zh-CN"
                          :default-placeholder="startDateValue"
                          :max-value="endDateValue"
                          :model-value="startDateValue"
                          @update:model-value="updateStartDate" />
                      </PopoverContent>
                    </Popover>
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="endDate" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>结束日期</span>
                  </FormLabel>
                  <FormControl>
                    <Popover v-model:open="endCalendarOpen">
                      <PopoverTrigger as-child>
                        <Button class="w-full justify-start font-normal" type="button" variant="outline" :disabled="saveLoading">
                          <CalendarDaysIcon class="size-4 text-muted-foreground" />
                          {{ values.endDate || "选择结束日期" }}
                        </Button>
                      </PopoverTrigger>
                      <PopoverContent align="start" class="z-51 w-auto p-0">
                        <Calendar
                          layout="month-and-year"
                          locale="zh-CN"
                          :default-placeholder="endDateValue"
                          :min-value="startDateValue"
                          :model-value="endDateValue"
                          @update:model-value="updateEndDate" />
                      </PopoverContent>
                    </Popover>
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>描述</FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-24" placeholder="说明公告内容、影响范围或处理建议" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="closeDialog">取消</Button>
          <Button type="submit" :disabled="saveLoading">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            {{ isEdit ? "保存" : "创建" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
