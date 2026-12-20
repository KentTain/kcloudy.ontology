<script lang="ts" setup>
import { Settings2Icon } from "lucide-vue-next";
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  type EntityReference,
  type Glossary,
  type GlossaryTerm,
  type GlossaryTermRelationType,
  metadataClient,
  type TagLabel,
} from "@/ontology/api/om";
import { formatMetadataTime, stripHtml, tagDisplayName } from "../glossary-utils";
import GlossaryTermRelationsDialog from "./GlossaryTermRelationsDialog.vue";
import {
  isSafeHttpUrl,
  normalizeRelatedTerms,
  referenceDisplayName,
  relationTypeDisplayName,
  termDetailPath,
  termDisplayName,
} from "./glossary-term-detail-types";

interface DisplayItem {
  key: string;
  label: string;
  to?: string;
  variant?: "default" | "secondary" | "destructive" | "outline";
}

interface OverviewRow {
  items?: DisplayItem[];
  key: string;
  label: string;
  multiline?: boolean;
  value?: string;
}

const props = defineProps<{
  glossary?: Glossary;
  term: GlossaryTerm;
  editable?: boolean;
}>();

const emit = defineEmits<(e: "relations-changed") => void>();

const relationTypes = ref<GlossaryTermRelationType[]>([]);
const relationsDialogOpen = ref(false);
const description = computed(() => stripHtml(props.term.description));
const rows = computed<OverviewRow[]>(() => [
  { items: referenceItems(props.term.domains), key: "domains", label: "域" },
  { items: referenceItems(props.term.owners), key: "owners", label: "所有者" },
  { items: referenceItems(props.term.reviewers), key: "reviewers", label: "审核者" },
  { items: tagItems(props.term.tags), key: "tags", label: "标签" },
  { items: textItems(props.term.synonyms), key: "synonyms", label: "同义词" },
  {
    key: "glossary",
    label: "所属业务术语",
    value: props.glossary
      ? termDisplayName(props.glossary)
      : referenceDisplayName(props.term.glossary),
  },
  {
    items: props.term.parent
      ? [
          {
            key: referenceKey(props.term.parent),
            label: referenceDisplayName(props.term.parent),
            to: referenceTermPath(props.term.parent),
            variant: "secondary",
          },
        ]
      : [],
    key: "parent",
    label: "父术语",
  },
  { key: "usageCount", label: "使用次数", value: countValue(props.term.usageCount) },
  { key: "childrenCount", label: "子术语数量", value: countValue(props.term.childrenCount) },
  { key: "updatedBy", label: "更新人", value: props.term.updatedBy || "--" },
  { key: "updatedAt", label: "更新时间", value: formatMetadataTime(props.term.updatedAt) },
  {
    key: "version",
    label: "版本",
    value: props.term.version === undefined ? "--" : `v${props.term.version}`,
  },
  { key: "description", label: "描述", multiline: true, value: description.value || "--" },
]);
const relatedTerms = computed(() => normalizeRelatedTerms(props.term.relatedTerms));

onMounted(() => {
  void loadRelationTypes();
});

async function loadRelationTypes() {
  try {
    const settings = await metadataClient.api.settings.getGlossaryTermRelationSettings();
    relationTypes.value = settings.relationTypes ?? [];
  } catch {
    relationTypes.value = [];
  }
}

function referenceItems(values?: EntityReference[]): DisplayItem[] {
  return (values ?? []).map((value) => ({
    key: referenceKey(value),
    label: referenceDisplayName(value),
    variant: "secondary",
  }));
}

function tagItems(values?: TagLabel[]): DisplayItem[] {
  return (values ?? []).map((value) => ({
    key: value.tagFQN || value.name || tagDisplayName(value),
    label: tagDisplayName(value),
    variant: "outline",
  }));
}

function textItems(values?: string[]): DisplayItem[] {
  return (values ?? []).map((value) => ({ key: value, label: value, variant: "outline" }));
}

function referenceKey(value: EntityReference) {
  return value.id || value.fullyQualifiedName || value.name || referenceDisplayName(value);
}

function referenceTermPath(value: EntityReference) {
  const fqn = value.fullyQualifiedName || value.name;
  return fqn ? termDetailPath(fqn) : undefined;
}

function countValue(value?: number) {
  return value === undefined ? "--" : String(value);
}

function isLastOverviewGridRow(index: number) {
  const length = rows.value.length;
  return index >= length - (length % 2 === 0 ? 2 : 1);
}

void [
  Badge,
  Button,
  GlossaryTermRelationsDialog,
  RouterLink,
  description,
  emit,
  isSafeHttpUrl,
  relatedTerms,
  relationTypeDisplayName,
  relationTypes,
  relationsDialogOpen,
  rows,
];
</script>

<template>
  <section class="grid gap-4 pb-4">
    <div class="overflow-hidden rounded-lg border bg-background">
      <div class="border-b bg-muted/60 px-4 py-3"><h2 class="text-sm font-medium">基础信息</h2></div>
      <div class="grid md:grid-cols-2">
        <div
          class="flex min-w-0 items-start justify-between gap-4 border-border/70 px-4 py-3"
          v-for="(row, index) in rows"
          :key="row.key"
          :class="[
            isLastOverviewGridRow(index) ? '' : 'border-b',
            row.multiline ? 'md:col-span-2' : 'md:odd:border-r',
          ]">
          <p class="shrink-0 text-[13px] font-medium text-muted-foreground">{{ row.label }}:</p>
          <div class="flex min-w-0 flex-1 flex-wrap justify-end gap-1.5" v-if="row.items">
            <Badge class="h-6 max-w-full rounded-lg px-2 leading-5" v-for="item in row.items" :key="item.key" :variant="item.variant || 'outline'">
              <RouterLink class="truncate hover:underline" v-if="item.to" :to="item.to">{{ item.label }}</RouterLink>
              <span class="truncate" v-else>{{ item.label }}</span>
            </Badge>
            <span class="text-sm text-muted-foreground" v-if="row.items.length === 0">--</span>
          </div>
          <p
            class="min-w-0 flex-1 text-right text-sm leading-6"
            v-else
            :class="row.multiline ? 'whitespace-pre-wrap wrap-break-word text-left text-foreground' : 'truncate font-medium'"
            :title="row.value">
            {{ row.value || "--" }}
          </p>
        </div>
      </div>
    </div>

    <div class="grid gap-4 lg:grid-cols-2">
      <div class="overflow-hidden rounded-lg border bg-background">
        <div class="border-b bg-muted/60 px-4 py-3"><h2 class="text-sm font-medium">参考资料</h2></div>
        <div class="divide-y" v-if="term.references?.length">
          <div
            class="flex h-12 min-w-0 items-center justify-between gap-4 px-4"
            v-for="(reference, index) in term.references"
            :key="`${reference.endpoint}-${index}`">
            <span class="min-w-0 flex-1 truncate text-sm font-medium" :title="reference.name || reference.endpoint">
              {{ reference.name || reference.endpoint || "--" }}
            </span>
            <a
              class="min-w-0 max-w-[55%] shrink-0 truncate text-sm text-primary hover:underline"
              rel="noopener noreferrer"
              target="_blank"
              v-if="isSafeHttpUrl(reference.endpoint)"
              :href="reference.endpoint"
              :title="reference.endpoint">
              {{ reference.endpoint }}
            </a>
            <span class="min-w-0 max-w-[55%] shrink-0 truncate text-sm text-muted-foreground" v-else-if="reference.endpoint" :title="reference.endpoint">
              {{ reference.endpoint }}
            </span>
            <span class="shrink-0 text-sm text-muted-foreground" v-else>--</span>
          </div>
        </div>
        <p class="flex h-12 items-center px-4 text-sm text-muted-foreground" v-else>--</p>
      </div>

      <div class="overflow-hidden rounded-lg border bg-background">
        <div class="flex items-center justify-between gap-2 border-b bg-muted/60 px-4 py-3">
          <h2 class="text-sm font-medium">关联术语</h2>
          <Button
            class="h-7 px-2 text-xs"
            data-testid="manage-related-terms"
            v-if="editable"
            size="sm"
            variant="ghost"
            @click="relationsDialogOpen = true">
            <Settings2Icon class="mr-1 size-3.5" /> 管理
          </Button>
        </div>
        <div class="divide-y" v-if="relatedTerms.length">
          <div
            class="flex h-12 min-w-0 items-center justify-between gap-4 px-4"
            v-for="relation in relatedTerms"
            :key="`${relation.relationType}-${referenceKey(relation.term)}`">
            <RouterLink
              class="min-w-0 flex-1 truncate text-sm font-medium text-primary hover:underline"
              v-if="referenceTermPath(relation.term)"
              :to="referenceTermPath(relation.term) || ''">
              {{ referenceDisplayName(relation.term) }}
            </RouterLink>
            <span class="min-w-0 flex-1 truncate text-sm font-medium" v-else>{{ referenceDisplayName(relation.term) }}</span>
            <Badge class="h-6 min-w-0 max-w-[55%] shrink-0 rounded-lg px-2 leading-5" variant="outline">
              <span class="truncate" :title="relation.relationType">{{ relationTypeDisplayName(relation.relationType, relationTypes) }}</span>
            </Badge>
          </div>
        </div>
        <p class="flex h-12 items-center px-4 text-sm text-muted-foreground" v-else>--</p>
      </div>
    </div>

    <GlossaryTermRelationsDialog :term="term" v-model:open="relationsDialogOpen" @changed="emit('relations-changed')" />
  </section>
</template>
