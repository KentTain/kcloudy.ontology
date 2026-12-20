<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { Button } from "@/components/ui/button";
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
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Domain } from "@/ontology/api/om";
import { type CreateDataProduct, type DataProduct, metadataClient } from "@/ontology/api/om";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import type { EntityReferenceOption } from "@/ontology/components/om/common/user-picker/entity-reference-option";
import { referencesFromOptions } from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import {
  domainDisplayName,
  domainFqn,
  normalizeTagOptionsForSubmit,
  referenceToExpertName,
} from "./domain-utils";

const props = defineProps<{
  open: boolean;
  domain?: Domain;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [value: DataProduct];
}>();

const schema = toTypedSchema(
  z.object({
    description: z.string().trim().min(1, "请输入描述"),
    displayName: z.string().trim().optional(),
    name: z
      .string()
      .trim()
      .min(1, "请输入名称")
      .regex(/^[A-Za-z0-9_][A-Za-z0-9_.-]*$/, "名称只能包含字母、数字、下划线、点和短横线"),
  })
);

const saveLoading = ref(false);
const selectedOwners = ref<EntityReferenceOption[]>([]);
const selectedExperts = ref<EntityReferenceOption[]>([]);
const selectedTags = ref<TagLabelOption[]>([]);
const selectedGlossaryTerms = ref<TagLabelOption[]>([]);
const currentDomainFqn = computed(() => (props.domain ? domainFqn(props.domain) : ""));

const { handleSubmit, resetForm } = useForm({
  initialValues: {
    description: "",
    displayName: "",
    name: "",
  },
  validationSchema: schema,
});

watch(
  () => props.open,
  (open) => {
    if (!open) {
      return;
    }
    resetForm({
      values: {
        description: "",
        displayName: "",
        name: "",
      },
    });
    selectedOwners.value = [];
    selectedExperts.value = [];
    selectedTags.value = [];
    selectedGlossaryTerms.value = [];
  }
);

const onSubmit = handleSubmit(async (values) => {
  if (!currentDomainFqn.value) {
    toast.error("缺少当前域，无法创建数据产品");
    return;
  }

  saveLoading.value = true;
  try {
    const payload: CreateDataProduct = {
      description: values.description.trim(),
      displayName: values.displayName?.trim() || undefined,
      domains: [currentDomainFqn.value],
      experts: selectedExperts.value
        .map((option) => referenceToExpertName(option.reference))
        .filter(Boolean),
      name: values.name.trim(),
      owners: referencesFromOptions(selectedOwners.value),
      tags: [
        ...normalizeTagOptionsForSubmit(selectedTags.value),
        ...normalizeTagOptionsForSubmit(selectedGlossaryTerms.value),
      ],
    };
    const saved = await metadataClient.api.dataProduct.createDataProduct(payload);
    toast.success("数据产品已创建");
    emit("saved", saved);
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "数据产品创建失败");
  } finally {
    saveLoading.value = false;
  }
});

function handleOpenChange(open: boolean) {
  if (!open && saveLoading.value) {
    return;
  }
  emit("update:open", open);
}
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-2xl flex-col gap-0 p-0 sm:max-w-2xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>添加数据产品</DialogTitle>
        <DialogDescription> 在 {{ domain ? domainDisplayName(domain) : "当前域" }} 下创建数据产品。 </DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid items-start gap-4 md:grid-cols-2">
              <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel><span class="text-destructive">*</span><span>名称</span></FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 Customer360" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>显示名称</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 客户 360" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <div class="grid items-start gap-4 md:grid-cols-1">
              <div class="grid gap-2">
                <Label>所有者</Label>
                <UserPicker multiple placeholder="选择所有者" v-model="selectedOwners" :disabled="saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label>专家</Label>
                <UserPicker multiple placeholder="选择专家" v-model="selectedExperts" :disabled="saveLoading" />
              </div>
            </div>

            <div class="grid items-start gap-4 md:grid-cols-1">
              <div class="grid gap-2">
                <Label>标签</Label>
                <TagPicker placeholder="选择标签" v-model="selectedTags" :disabled="saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label>术语</Label>
                <GlossaryTermPicker placeholder="选择术语" v-model="selectedGlossaryTerms" :disabled="saveLoading" />
              </div>
            </div>
            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel><span class="text-destructive">*</span><span>描述</span></FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-18" placeholder="说明数据产品的目标用户、包含资产和服务边界" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="handleOpenChange(false)">取消</Button>
          <Button type="submit" :disabled="saveLoading || !currentDomainFqn">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            创建
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
