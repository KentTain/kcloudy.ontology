<template>
  <div class="grid gap-4" v-if="fields.length">
    <!-- 顶层必填为基本配置、选填为高级配置（默认折叠）；单侧为空时不分组直接平铺 -->
    <template v-if="split">
      <ConnectionSchemaField
        v-for="field in basicFields"
        :key="field.path.join('.')"
        :data="modelValue"
        :errors="errors"
        :field="field"
        @update:data="handleDataUpdate" />
      <Collapsible :default-open="false" v-model:open="advancedOpen">
        <CollapsibleTrigger
          class="flex w-fit items-center gap-1.5 rounded-md px-2 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          type="button">
          <ChevronDownIcon class="size-4 shrink-0 transition-transform" :class="advancedOpen ? 'rotate-180' : ''" />
          高级配置
          <span class="text-xs font-normal">{{ advancedFields.length }} 项</span>
        </CollapsibleTrigger>
        <CollapsibleContent class="grid gap-4 pt-4">
          <ConnectionSchemaField
            v-for="field in advancedFields"
            :key="field.path.join('.')"
            :data="modelValue"
            :errors="errors"
            :field="field"
            @update:data="handleDataUpdate" />
        </CollapsibleContent>
      </Collapsible>
    </template>
    <template v-else>
      <ConnectionSchemaField
        v-for="field in fields"
        :key="field.path.join('.')"
        :data="modelValue"
        :errors="errors"
        :field="field"
        @update:data="handleDataUpdate" />
    </template>
  </div>
  <div class="rounded-md border border-dashed px-4 py-8 text-center text-sm text-muted-foreground" v-else>当前连接器暂无可用连接配置。</div>
</template>

<script lang="ts" setup>
import { ChevronDownIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { ServiceCategory } from "@/ontology/api/om";

import ConnectionSchemaField from "./ConnectionSchemaField.vue";
import {
  DATABASE_BASIC_FIELD_KEYS,
  getConnectionSchemaFields,
  splitBasicAdvancedFields,
} from "./connection-schema-utils";

const props = defineProps<{
  errors: Record<string, string>;
  modelValue: Record<string, unknown>;
  serviceCategory: ServiceCategory;
  serviceType: string;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: Record<string, unknown>];
}>();

const fields = computed(() => getConnectionSchemaFields(props.serviceCategory, props.serviceType));
// 数据库服务基本配置补入连接协议与认证配置类型（认证内含密码）
const extraBasicKeys = computed(() =>
  props.serviceCategory === "databaseServices" ? DATABASE_BASIC_FIELD_KEYS : []
);
const grouped = computed(() => splitBasicAdvancedFields(fields.value, extraBasicKeys.value));
const basicFields = computed(() => grouped.value.basic);
const advancedFields = computed(() => grouped.value.advanced);
const split = computed(() => basicFields.value.length > 0 && advancedFields.value.length > 0);

// 校验错误出现时自动展开高级区（折叠区内的必填错误需要可见）
const advancedOpen = ref(false);
watch(
  () => Object.keys(props.errors).length,
  (count) => {
    if (count > 0) {
      advancedOpen.value = true;
    }
  }
);

function handleDataUpdate(value: Record<string, unknown>) {
  emit("update:modelValue", value);
}

void [
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
  ConnectionSchemaField,
  ChevronDownIcon,
  advancedFields,
  advancedOpen,
  basicFields,
  emit,
  extraBasicKeys,
  fields,
  handleDataUpdate,
  split,
];
</script>
