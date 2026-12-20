<script lang="ts" setup>
import { parseDate } from "@internationalized/date";
import { BrushCleaningIcon, CalendarDaysIcon } from "lucide-vue-next";
import type { DateValue } from "reka-ui";
import { computed, ref } from "vue";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import ApiSearchFilterDropdown, {
  type ApiSearchOptionMapper,
} from "@/ontology/components/om/search/ApiSearchFilterDropdown.vue";
import type {
  SearchFilterField,
  SearchFilterOption,
} from "@/ontology/components/om/search/search-filter.types";
import { getDefaultDateRange } from "./data-quality-utils";

const props = defineProps<{
  certification: SearchFilterOption[];
  dataProducts: SearchFilterOption[];
  endDate: string;
  glossaryTerms: SearchFilterOption[];
  hiddenFilters?: string[];
  owner: SearchFilterOption[];
  startDate: string;
  tags: SearchFilterOption[];
  tier: SearchFilterOption[];
}>();

const emit = defineEmits<{
  "update:certification": [value: SearchFilterOption[]];
  "update:dataProducts": [value: SearchFilterOption[]];
  "update:endDate": [value: string];
  "update:glossaryTerms": [value: SearchFilterOption[]];
  "update:owner": [value: SearchFilterOption[]];
  "update:startDate": [value: string];
  "update:tags": [value: SearchFilterOption[]];
  "update:tier": [value: SearchFilterOption[]];
  reset: [];
}>();

const startCalendarOpen = ref(false);
const endCalendarOpen = ref(false);

const startDateValue = computed(() => dateStringToValue(props.startDate));
const endDateValue = computed(() => dateStringToValue(props.endDate));

const ownerField: SearchFilterField = {
  key: "owner",
  label: "所有者",
  singleSelect: true,
};
const tierField: SearchFilterField = {
  key: "tier",
  label: "分级",
};
const certificationField: SearchFilterField = {
  key: "certification",
  label: "认证",
};
const tagsField: SearchFilterField = {
  key: "tags",
  label: "标签",
};
const glossaryTermsField: SearchFilterField = {
  key: "glossaryTerms",
  label: "术语",
};
const dataProductsField: SearchFilterField = {
  key: "dataProducts",
  label: "数据产品",
};
const ownerQueryFilter: Record<string, unknown> = {
  query: {
    bool: {
      minimum_should_match: 1,
      should: [{ term: { isBot: "false" } }, { match: { teamType: "Group" } }],
    },
  },
};

const ownerOptionMapper: ApiSearchOptionMapper = (source) => {
  if (source.isBot === true || source.isBot === "true") {
    return null;
  }

  const key = getSourceString(source, ["name", "fullyQualifiedName", "id"]);
  if (!key) {
    return null;
  }

  return {
    description: source.entityType === "team" ? "团队" : "用户",
    key,
    label: getSourceString(source, ["displayName", "name", "fullyQualifiedName"]) ?? key,
  };
};

const tagOptionMapper: ApiSearchOptionMapper = (source) => {
  const key = getSourceString(source, ["fullyQualifiedName", "name", "id"]);
  if (!key) {
    return null;
  }

  const classification = getSourceRecord(source.classification);
  const classificationName = getSourceString(classification, ["name", "displayName"]);
  const tagName = getSourceString(source, ["name", "displayName"]);

  return {
    key,
    label: [classificationName, tagName].filter(Boolean).join(".") || key,
  };
};

const namedEntityOptionMapper: ApiSearchOptionMapper = (source) => {
  const key = getSourceString(source, ["fullyQualifiedName", "name", "id"]);
  if (!key) {
    return null;
  }

  return {
    key,
    label: getSourceString(source, ["displayName", "name", "fullyQualifiedName"]) ?? key,
  };
};

const fullyQualifiedNameOptionMapper: ApiSearchOptionMapper = (source) => {
  const key = getSourceString(source, ["fullyQualifiedName", "name", "id"]);
  if (!key) {
    return null;
  }

  return {
    key,
    label: key,
  };
};

function getSourceRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function getSourceString(source: Record<string, unknown>, keys: string[]): string | undefined {
  for (const key of keys) {
    const value = source[key];
    if (typeof value === "string" && value.trim()) {
      return value;
    }
    if (typeof value === "number") {
      return String(value);
    }
  }

  return undefined;
}

function buildWildcardQuery(value: string) {
  return value ? `*${value}*` : "*";
}

function buildTagQuery(value: string, classification?: "Certification" | "Tier") {
  const query = buildWildcardQuery(value);
  if (classification) {
    return `${query} AND disabled:false AND classification.name:${classification}`;
  }

  return `${query} AND disabled:false AND !classification.name:Tier AND !classification.name:Certification`;
}

function buildOwnerQuery(value: string) {
  return buildWildcardQuery(value);
}

function buildGlossaryTermQuery(value: string) {
  return buildWildcardQuery(value);
}

function buildDataProductQuery(value: string) {
  return buildWildcardQuery(value);
}

function isHidden(key: string) {
  return props.hiddenFilters?.includes(key) === true;
}

function dateStringToValue(value: string) {
  try {
    return value ? parseDate(value) : undefined;
  } catch {
    return undefined;
  }
}

function updateStart(value: DateValue | undefined) {
  if (!value) {
    return;
  }

  emit("update:startDate", value.toString());
  startCalendarOpen.value = false;
}

function updateEnd(value: DateValue | undefined) {
  if (!value) {
    return;
  }

  emit("update:endDate", value.toString());
  endCalendarOpen.value = false;
}

function resetDateRange() {
  const range = getDefaultDateRange();
  emit("update:certification", []);
  emit("update:dataProducts", []);
  emit("update:startDate", range.startDate);
  emit("update:endDate", range.endDate);
  emit("update:glossaryTerms", []);
  emit("update:owner", []);
  emit("update:tags", []);
  emit("update:tier", []);
  emit("reset");
}

void [
  ApiSearchFilterDropdown,
  BrushCleaningIcon,
  Button,
  Calendar,
  CalendarDaysIcon,
  Popover,
  PopoverContent,
  PopoverTrigger,
  buildDataProductQuery,
  buildGlossaryTermQuery,
  buildOwnerQuery,
  buildTagQuery,
  certificationField,
  dataProductsField,
  endDateValue,
  fullyQualifiedNameOptionMapper,
  glossaryTermsField,
  namedEntityOptionMapper,
  ownerField,
  ownerOptionMapper,
  ownerQueryFilter,
  resetDateRange,
  startDateValue,
  tagOptionMapper,
  tagsField,
  tierField,
  updateEnd,
  updateStart,
];
</script>

<template>
  <div class="rounded-md  bg-background ">
    <div class="flex min-w-0 flex-wrap items-center  gap-3">
      <ApiSearchFilterDropdown
        single-select
        :field="ownerField"
        :index="['user', 'team']"
        :option-mapper="ownerOptionMapper"
        :query-builder="buildOwnerQuery"
        :query-filter="ownerQueryFilter"
        :selected-keys="owner"
        @update:selected-keys="(value) => emit('update:owner', value)" />

      <ApiSearchFilterDropdown
        index="tag"
        :field="tierField"
        :option-mapper="tagOptionMapper"
        :query-builder="(value) => buildTagQuery(value, 'Tier')"
        :selected-keys="tier"
        @update:selected-keys="(value) => emit('update:tier', value)" />

      <ApiSearchFilterDropdown
        index="tag"
        :field="certificationField"
        :option-mapper="tagOptionMapper"
        :query-builder="(value) => buildTagQuery(value, 'Certification')"
        :selected-keys="certification"
        @update:selected-keys="(value) => emit('update:certification', value)" />

      <ApiSearchFilterDropdown
        index="tag"
        :field="tagsField"
        :option-mapper="tagOptionMapper"
        :query-builder="buildTagQuery"
        :selected-keys="tags"
        @update:selected-keys="(value) => emit('update:tags', value)" />

      <ApiSearchFilterDropdown
        index="glossaryTerm"
        v-if="!isHidden('glossaryTerms')"
        :field="glossaryTermsField"
        :option-mapper="fullyQualifiedNameOptionMapper"
        :query-builder="buildGlossaryTermQuery"
        :selected-keys="glossaryTerms"
        @update:selected-keys="(value) => emit('update:glossaryTerms', value)" />

      <ApiSearchFilterDropdown
        index="dataProduct"
        :field="dataProductsField"
        :option-mapper="namedEntityOptionMapper"
        :query-builder="buildDataProductQuery"
        :selected-keys="dataProducts"
        @update:selected-keys="(value) => emit('update:dataProducts', value)" />

      <div class="flex items-center gap-3">
        <div class="flex flex-wrap items-center gap-2 rounded-md border bg-background px-2 py-[3px] shadow-xs">
          <CalendarDaysIcon class="size-4 text-muted-foreground" />
          <Popover v-model:open="startCalendarOpen">
            <PopoverTrigger as-child>
              <Button class="h-7 px-2 font-normal" size="sm" type="button" variant="ghost">
                {{ startDate }}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" class="w-auto p-0">
              <Calendar
                layout="month-and-year"
                :default-placeholder="startDateValue"
                :max-value="endDateValue"
                :model-value="startDateValue"
                @update:model-value="updateStart" />
            </PopoverContent>
          </Popover>
          <span class="text-muted-foreground">-</span>
          <Popover v-model:open="endCalendarOpen">
            <PopoverTrigger as-child>
              <Button class="h-7 px-2 font-normal" size="sm" type="button" variant="ghost">
                {{ endDate }}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" class="w-auto p-0">
              <Calendar
                layout="month-and-year"
                :default-placeholder="endDateValue"
                :min-value="startDateValue"
                :model-value="endDateValue"
                @update:model-value="updateEnd" />
            </PopoverContent>
          </Popover>
        </div>

        <Button size="sm" type="button" @click="resetDateRange">
          <BrushCleaningIcon class="size-4" />
          重置
        </Button>
      </div>
    </div>
  </div>
</template>
