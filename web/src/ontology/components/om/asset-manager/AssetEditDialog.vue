<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref, watch } from "vue";
import * as z from "zod";
import { Button } from "@/components/ui/button";
import { FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import DomainPicker from "@/ontology/components/om/common/domain-picker/DomainPicker.vue";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import {
  normalizeTagForSubmit,
  type TagLabelOption,
  tagOptionsFromLabels,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";
import TierSelectPicker from "@/ontology/components/om/common/tier-select-picker/TierSelectPicker.vue";
import {
  type EntityReferenceOption,
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import type { AssetMetadataEditValues, AssetRecord } from "./asset-manager-types";
import {
  getAssetDisplayName,
  getAssetTypeLabel,
  getEditableClassificationTags,
} from "./asset-manager-utils";

interface AssetEditFormValues {
  description: string;
  displayName: string;
}

const props = defineProps<{
  asset?: AssetRecord;
  open: boolean;
  submitting: boolean;
}>();

const emit = defineEmits<{
  save: [asset: AssetRecord, values: AssetMetadataEditValues];
  "update:open": [value: boolean];
}>();

const formSchema = toTypedSchema(
  z.object({
    description: z.string().max(4000, "描述不能超过 4000 个字符"),
    displayName: z.string().trim().max(256, "显示名称不能超过 256 个字符"),
  })
);

const ownerDraft = ref<EntityReferenceOption[]>([]);
const domainDraft = ref<EntityReferenceOption | null>(null);
const tagDraft = ref<TagLabelOption[]>([]);
const glossaryDraft = ref<TagLabelOption[]>([]);
const tierDraft = ref<TagLabelOption | null>(null);

const editable = computed(() => Boolean(props.asset));
const title = computed(() =>
  props.asset ? `编辑 ${getAssetDisplayName(props.asset)}` : "编辑资产"
);
const description = computed(() =>
  props.asset
    ? `${getAssetTypeLabel(props.asset)} · ${props.asset.fullyQualifiedName || props.asset.name || "-"}`
    : "编辑资产元数据"
);

const { handleSubmit, resetForm } = useForm<AssetEditFormValues>({
  initialValues: emptyValues(),
  validationSchema: formSchema,
});

watch(
  () => [props.open, props.asset] as const,
  ([open]) => {
    if (!open) {
      return;
    }
    resetDialog();
  },
  { immediate: true }
);

const submit = handleSubmit((values) => {
  if (!props.asset || !editable.value) {
    return;
  }

  emit("save", props.asset, {
    description: values.description,
    displayName: values.displayName,
    domain: domainDraft.value?.reference,
    glossaryTerms: normalizeTagsForSubmit(glossaryDraft.value),
    owners: referencesFromOptions(ownerDraft.value) ?? [],
    tags: normalizeTagsForSubmit(tagDraft.value),
    tier: tierDraft.value?.tag ? normalizeTagForSubmit(tierDraft.value.tag) : undefined,
  });
});

function resetDialog() {
  const current = props.asset;
  resetForm({
    values: current
      ? {
          description: stripHtml(current.description),
          displayName:
            current.displayName?.trim() || current.name?.trim() || current.fullyQualifiedName || "",
        }
      : emptyValues(),
  });
  ownerDraft.value = optionsFromReferences(current?.owners);
  domainDraft.value = optionsFromReferences(current?.domains, "fqn")[0] ?? null;
  tagDraft.value = tagOptionsFromLabels(current ? getEditableClassificationTags(current) : []);
  glossaryDraft.value = tagOptionsFromLabels(current?.glossaryTerms);
  tierDraft.value = current?.tier ? (tagOptionsFromLabels([current.tier])[0] ?? null) : null;
}

function emptyValues(): AssetEditFormValues {
  return {
    description: "",
    displayName: "",
  };
}

function normalizeTagsForSubmit(options: TagLabelOption[]) {
  return options.map((option) => normalizeTagForSubmit(option.tag));
}

function stripHtml(value?: string) {
  return (
    value
      ?.replace(/<[^>]*>/g, " ")
      .replace(/\s+/g, " ")
      .trim() ?? ""
  );
}

function updateOpen(value: boolean) {
  if (!props.submitting) {
    emit("update:open", value);
  }
}
</script>

<template>
  <Sheet :open="open" @update:open="updateOpen">
    <SheetContent class="w-full gap-0 overflow-hidden p-0 data-[side=right]:sm:max-w-xl">
      <SheetHeader class="shrink-0 border-b px-6 py-5">
        <SheetTitle>{{ title }}</SheetTitle>
        <SheetDescription class="break-all">{{ description }}</SheetDescription>
      </SheetHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="asset-edit-form" @submit.prevent="submit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>显示名称</FormLabel>
                <FormControl>
                  <Input v-bind="componentField" placeholder="请输入显示名称" :disabled="submitting || !editable" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>描述</FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-20" placeholder="请输入描述" :disabled="submitting || !editable" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <div class="grid gap-4 md:grid-cols-1">
              <div class="grid gap-2">
                <Label>所有者</Label>
                <UserPicker multiple placeholder="选择所有者" v-model="ownerDraft" :disabled="submitting || !editable" />
              </div>

              <div class="grid gap-2">
                <Label>域</Label>
                <DomainPicker clearable placeholder="选择域" v-model="domainDraft" :disabled="submitting || !editable" />
              </div>
            </div>

            <div class="grid gap-2">
              <Label>分级</Label>
              <TierSelectPicker placeholder="选择分级" v-model="tierDraft" :disabled="submitting || !editable" />
            </div>

            <div class="grid gap-2">
              <Label>标签</Label>
              <TagPicker placeholder="选择标签" v-model="tagDraft" :disabled="submitting || !editable" />
            </div>

            <div class="grid gap-2">
              <Label>术语</Label>
              <GlossaryTermPicker placeholder="选择术语" v-model="glossaryDraft" :disabled="submitting || !editable" />
            </div>
          </div>
        </div>

        <SheetFooter class="shrink-0 border-t px-6 py-4">
          <div class="flex items-center gap-2 justify-end">
            <Button class="w-20" type="button" variant="outline" :disabled="submitting" @click="updateOpen(false)"> 关闭 </Button>
            <Button class="w-20" type="submit" :disabled="submitting || !asset || !editable">
              <Loader2Icon class="size-4 animate-spin" v-if="submitting" />
              {{ submitting ? "保存中..." : "保存" }}
            </Button>
          </div>
        </SheetFooter>
      </form>
    </SheetContent>
  </Sheet>
</template>
