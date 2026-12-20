<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] min-h-[90vh] max-w-5xl flex-col gap-0 p-0 sm:max-w-5xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ isEdit ? "编辑契约" : "通过 UI 创建契约" }}</DialogTitle>
        <DialogDescription
          >{{ isEdit ? "更新当前资产的数据契约内容。" : "为当前资产创建数据契约，保存后会提交到 Data Contracts API。" }}</DialogDescription
        >
      </DialogHeader>

      <form class="flex min-h-0 flex-1 overflow-hidden" id="contract-create-form" @submit="onSubmit">
        <aside class="w-64 shrink-0 border-r bg-muted/10 px-4 py-5">
          <nav class="grid gap-1">
            <button
              class="rounded-md px-3 py-2 text-left transition hover:bg-muted/80"
              type="button"
              v-for="section in sections"
              :key="section.value"
              :class="activeSection === section.value ? 'bg-muted' : ''"
              @click="activeSection = section.value">
              <span class="flex items-center gap-2 truncate text-sm font-medium" :class="activeSection === section.value ? 'text-primary' : 'text-foreground'">
                <div class="shrink-0 bg-muted rounded-md w-9 h-9 flex items-center justify-center">
                  <component class="size-4 shrink-0" :is="section.icon" />
                </div>

                <div class="flex flex-col gap-1">
                  <span class="truncate">{{ section.label }}</span>
                  <span class="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{{ section.description }}</span>
                </div>
              </span>
            </button>
          </nav>
        </aside>

        <div class="flex min-h-0 flex-1 flex-col">
          <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
            <section class="mx-auto grid max-w-3xl gap-5" v-if="activeSection === 'details'">
              <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>契约标题</span>
                  </FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="customers_contract" :disabled="saving || isEdit" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="owners" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>所有者</FormLabel>
                  <FormControl>
                    <UserPicker multiple placeholder="请选择所有者" v-model="selectedOwners" :disabled="saving" :max-tag-count="2" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>描述</FormLabel>
                  <FormControl>
                    <Textarea v-bind="componentField" class="min-h-28" placeholder="说明契约目标、适用范围和业务约束" :disabled="saving" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </section>

            <section class="mx-auto grid max-w-3xl gap-5" v-else-if="activeSection === 'terms'">
              <FormField name="termsOfUse" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>服务条款</FormLabel>
                  <FormControl>
                    <Textarea v-bind="componentField" class="min-h-96" placeholder="面向用户和 AI Agent 的契约使用条款" :disabled="saving" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </section>

            <section class="mx-auto grid max-w-3xl gap-5" v-else-if="activeSection === 'schema'">
              <div class="overflow-hidden rounded-md border">
                <div class="flex items-center justify-between border-b px-3 py-2">
                  <span class="text-sm font-medium">选择当前资产字段</span>
                  <Badge class="rounded-md" variant="secondary">{{ selectedColumnFqns.length }} / {{ flatColumnOptions.length }}</Badge>
                </div>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead class="w-11">
                        <div class="flex items-center justify-center">
                          <Checkbox
                            aria-label="选择全部契约字段"
                            :disabled="saving || flatColumnOptions.length === 0"
                            :model-value="schemaHeaderChecked"
                            @update:model-value="toggleAllColumns" />
                        </div>
                      </TableHead>
                      <TableHead>名称</TableHead>
                      <TableHead>类型</TableHead>
                      <TableHead>约束类型</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    <TableRow
                      class="cursor-pointer"
                      v-for="item in flatColumnOptions"
                      :key="item.key"
                      @click="!saving && toggleColumn(item.key, !selectedColumnFqns.includes(item.key))">
                      <TableCell class="w-11">
                        <div class="flex items-center justify-center">
                          <Checkbox
                            :aria-label="`选择字段 ${item.column.name}`"
                            :disabled="saving"
                            :model-value="selectedColumnFqns.includes(item.key)"
                            @click.stop="()=>void 0"
                            @update:model-value="(checked) => toggleColumn(item.key, checked === true)" />
                        </div>
                      </TableCell>
                      <TableCell class="font-medium">
                        <span :style="{ paddingLeft: `${item.level * 14}px` }">{{ item.column.name }}</span>
                      </TableCell>
                      <TableCell>{{ item.column.dataTypeDisplay || item.column.dataType || "-" }}</TableCell>
                      <TableCell>{{ item.column.constraint || "-" }}</TableCell>
                    </TableRow>
                    <TableRow v-if="flatColumnOptions.length === 0">
                      <TableCell class="h-28 text-center text-sm text-muted-foreground" colspan="4"> 当前实体未提供字段 </TableCell>
                    </TableRow>
                  </TableBody>
                </Table>
              </div>
            </section>

            <section class="mx-auto grid max-w-3xl gap-4" v-else-if="activeSection === 'semantics'">
              <FormField name="semantics" v-slot="{ handleChange, value }" :validate-on-blur="false">
                <FormItem>
                  <FormControl>
                    <ContractSemanticRulesForm :disabled="saving" :model-value="semanticRulesValue(value)" @update:model-value="handleChange" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </section>

            <section class="mx-auto grid max-w-3xl gap-4" v-else-if="activeSection === 'security'">
              <FormField name="dataClassification" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>数据分类</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="数据分类名称，多个使用逗号分隔" :disabled="saving" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <div class="flex items-center justify-between">
                <div>
                  <h3 class="text-sm font-medium">访问策略</h3>
                  <p class="text-xs text-muted-foreground">定义契约中的访问策略和身份标识。</p>
                </div>
                <Button size="sm" type="button" variant="outline" :disabled="saving" @click="addPolicy">
                  <PlusIcon class="size-4" />
                  添加策略
                </Button>
              </div>

              <div class="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground" v-if="policyFields.length === 0">
                暂无访问策略
              </div>

              <div class="grid gap-3 rounded-md border p-3" v-for="(field, index) in policyFields" :key="field.key">
                <div class="flex items-center justify-between gap-2">
                  <span class="text-sm font-medium">策略 ({{ index + 1 }})</span>
                  <Button size="icon" type="button" variant="ghost" :disabled="saving" @click="removePolicy(index)">
                    <Trash2Icon class="size-4 text-destructive" />
                  </Button>
                </div>
                <FormField v-slot="{ componentField }" :name="`policies[${index}].accessPolicy`" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>访问策略</FormLabel>
                    <FormControl>
                      <Input v-bind="componentField" placeholder="访问策略" :disabled="saving" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>
                <FormField v-slot="{ componentField }" :name="`policies[${index}].identitiesText`" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>身份标识</FormLabel>
                    <FormControl>
                      <Input v-bind="componentField" placeholder="身份标识，逗号分隔" :disabled="saving" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>
                <div class="grid gap-3 border-t border-dashed pt-3">
                  <div class="flex items-center justify-between gap-2">
                    <div>
                      <h4 class="text-sm font-medium">行过滤</h4>
                      <p class="text-xs text-muted-foreground">按列和值限制可访问的数据行。</p>
                    </div>
                    <Button size="sm" type="button" variant="outline" :disabled="saving" @click="addRowFilter(index)">
                      <PlusIcon class="size-4" />
                      添加行过滤
                    </Button>
                  </div>
                  <div
                    class="rounded-md border border-dashed px-3 py-5 text-center text-sm text-muted-foreground"
                    v-if="!values.policies[index]?.rowFilters?.length">
                    暂无行过滤
                  </div>
                  <div class="grid gap-3 rounded-md bg-muted p-3" v-for="(_filter, filterIndex) in values.policies[index]?.rowFilters ?? []" :key="filterIndex">
                    <div class="flex items-center justify-between gap-2">
                      <span class="text-sm font-medium">行过滤 ({{ filterIndex + 1 }})</span>
                      <Button size="icon" type="button" variant="ghost" :disabled="saving" @click="removeRowFilter(index, filterIndex)">
                        <Trash2Icon class="size-4 text-destructive" />
                      </Button>
                    </div>
                    <div class="grid gap-3 md:grid-cols-2">
                      <FormField v-slot="{ handleChange, value }" :name="`policies[${index}].rowFilters[${filterIndex}].columnName`" :validate-on-blur="false">
                        <FormItem>
                          <FormLabel>列名</FormLabel>
                          <FormControl>
                            <UniversalSelect
                              class="bg-white"
                              clearable
                              empty-text="暂无字段"
                              placeholder="选择列"
                              :disabled="saving"
                              :model-value="optionFromValue(value, rowFilterColumnOptions)"
                              :options="rowFilterColumnOptions"
                              @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                          </FormControl>
                          <FormMessage />
                        </FormItem>
                      </FormField>
                      <FormField v-slot="{ componentField }" :name="`policies[${index}].rowFilters[${filterIndex}].valuesText`" :validate-on-blur="false">
                        <FormItem>
                          <FormLabel>值</FormLabel>
                          <FormControl>
                            <Input v-bind="componentField" class="bg-white" placeholder="多个值使用逗号分隔" :disabled="saving" />
                          </FormControl>
                          <FormMessage />
                        </FormItem>
                      </FormField>
                    </div>
                  </div>
                </div>
              </div>
            </section>

            <section class="mx-auto grid max-w-3xl gap-4" v-else-if="activeSection === 'quality'">
              <div v-if="qualityEntityLink">
                <ContractQualityTestCasePicker
                  :disabled="saving"
                  :entity-link="qualityEntityLink"
                  :include-ids="selectedQualityIds"
                  :selected-test-case-map="selectedQualityTestCaseMap"
                  @update:include-ids="setSelectedQualityIds"
                  @update:selected-test-case-map="setSelectedQualityTestCaseMap" />
              </div>
              <div class="rounded-md border border-dashed px-3 py-8 text-center text-sm text-muted-foreground" v-else>
                当前实体缺少表 FQN，无法加载测试用例列表。
              </div>
            </section>

            <section class="mx-auto grid max-w-3xl gap-5" v-else>
              <div class="grid gap-4 md:grid-cols-2 items-start">
                <FormField name="sla.refreshFrequencyInterval" v-slot="{ componentField }" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>
                      <span class="text-destructive">*</span>
                      <span>刷新频率间隔</span>
                    </FormLabel>
                    <FormControl>
                      <Input v-bind="componentField" min="0" placeholder="输入间隔" type="number" :disabled="saving" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>

                <FormField name="sla.refreshFrequencyUnit" v-slot="{ handleChange, value }" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>
                      <span class="text-destructive">*</span>
                      <span>刷新频率单位</span>
                    </FormLabel>
                    <FormControl>
                      <UniversalSelect
                        clearable
                        placeholder="选择单位"
                        :disabled="saving"
                        :model-value="optionFromValue(value, refreshFrequencyUnitOptions)"
                        :options="refreshFrequencyUnitOptions"
                        @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>

                <FormField name="sla.maxLatencyValue" v-slot="{ componentField }" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>
                      <span class="text-destructive">*</span>
                      <span>最大延迟值</span>
                    </FormLabel>
                    <FormControl>
                      <Input v-bind="componentField" min="0" placeholder="输入最大延迟值" type="number" :disabled="saving" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>

                <FormField name="sla.maxLatencyUnit" v-slot="{ handleChange, value }" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>
                      <span class="text-destructive">*</span>
                      <span>最大延迟单位</span>
                    </FormLabel>
                    <FormControl>
                      <UniversalSelect
                        clearable
                        placeholder="选择单位"
                        :disabled="saving"
                        :model-value="optionFromValue(value, maxLatencyUnitOptions)"
                        :options="maxLatencyUnitOptions"
                        @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>

                <FormField name="sla.retentionPeriod" v-slot="{ componentField }" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>
                      <span class="text-destructive">*</span>
                      <span>保留周期</span>
                    </FormLabel>
                    <FormControl>
                      <Input v-bind="componentField" min="0" placeholder="输入保留周期" type="number" :disabled="saving" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>

                <FormField name="sla.retentionUnit" v-slot="{ handleChange, value }" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>
                      <span class="text-destructive">*</span>
                      <span>保留单位</span>
                    </FormLabel>
                    <FormControl>
                      <UniversalSelect
                        clearable
                        placeholder="选择单位"
                        :disabled="saving"
                        :model-value="optionFromValue(value, retentionUnitOptions)"
                        :options="retentionUnitOptions"
                        @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>

                <FormField name="sla.availabilityTime" v-slot="{ componentField }" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>可用时间</FormLabel>
                    <FormControl>
                      <Input
                        v-bind="componentField"
                        class="bg-background appearance-none [&::-webkit-calendar-picker-indicator]:hidden [&::-webkit-calendar-picker-indicator]:appearance-none"
                        id="time-picker"
                        placeholder="10:30:00"
                        step="1"
                        type="time"
                        :disabled="saving" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>

                <FormField name="sla.timezone" v-slot="{ handleChange, value }" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>时区</FormLabel>
                    <FormControl>
                      <UniversalSelect
                        clearable
                        empty-text="暂无时区"
                        placeholder="选择时区"
                        :disabled="saving"
                        :model-value="optionFromValue(value, timezoneOptions)"
                        :options="timezoneOptions"
                        @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>

                <FormField name="sla.columnName" v-slot="{ handleChange, value }" :validate-on-blur="false">
                  <FormItem class="md:col-span-2">
                    <FormLabel>关联字段</FormLabel>
                    <FormControl>
                      <UniversalSelect
                        clearable
                        empty-text="暂无字段"
                        placeholder="选择字段"
                        :disabled="saving"
                        :model-value="optionFromValue(value, columnSelectOptions)"
                        :options="columnSelectOptions"
                        @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>
              </div>
            </section>
          </div>

          <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
            <Button type="button" variant="outline" :disabled="saving" @click="emit('update:open', false)">取消</Button>
            <Button type="submit" :disabled="saving || !entityId">
              <Loader2Icon class="size-4 animate-spin" v-if="saving" />
              <FileCheck2Icon class="size-4" v-else />
              {{ isEdit ? "保存修改" : "保存契约" }}
            </Button>
          </DialogFooter>
        </div>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import {
  Columns3Icon,
  FileCheck2Icon,
  FileTextIcon,
  GaugeIcon,
  Loader2Icon,
  PlusIcon,
  ScrollTextIcon,
  ShieldCheckIcon,
  SparklesIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { useFieldArray, useForm } from "vee-validate";
import { type Component, computed, ref, shallowRef, watch } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { UniversalSelect } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import {
  type CreateDataContractRequest,
  type DataContractColumn,
  type DataContractEntity,
  type DataContractPolicy,
  type DataContractSemanticsRule,
  type DataContractSla,
  metadataClient,
  type SettingsEntityReference,
  type TableColumn,
  type TestCase,
} from "@/ontology/api/om";
import type { EntityReferenceOption } from "@/ontology/components/om/common/user-picker/entity-reference-option";
import {
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import { generateEntityLink } from "@/ontology/components/om/observability/data-quality/data-quality-utils";
import ContractQualityTestCasePicker from "./ContractQualityTestCasePicker.vue";
import ContractSemanticRulesForm, {
  type ContractSemanticRuleFormValue,
} from "./ContractSemanticRulesForm.vue";
import {
  buildContractPatch,
  columnsToContractColumns,
  compactPolicies,
  compactSemantics,
  normalizeContractName,
  sanitizeCreateContract,
  splitCsv,
} from "./contract-utils";

interface SelectOption<T extends string = string> {
  label: string;
  value: T;
}

type ContractSection =
  | "details"
  | "terms"
  | "schema"
  | "semantics"
  | "security"
  | "quality"
  | "sla";

interface ContractFormValues {
  dataClassification: string;
  description: string;
  name: string;
  policies: Array<{
    accessPolicy: string;
    identitiesText: string;
    rowFilters: Array<{
      columnName: string;
      valuesText: string;
    }>;
  }>;
  semantics: Array<{
    description: string;
    enabled: boolean;
    jsonTree?: string;
    name: string;
    rule: string;
  }>;
  sla: {
    availabilityTime: string;
    columnName: string;
    maxLatencyUnit: string;
    maxLatencyValue: string;
    refreshFrequencyInterval: string;
    refreshFrequencyUnit: string;
    retentionPeriod: string;
    retentionUnit: string;
    timezone: string;
  };
  termsOfUse: string;
}

const props = withDefaults(
  defineProps<{
    columns?: TableColumn[];
    entityFqn?: string;
    entityId?: string;
    entityName?: string;
    entityType: string;
    existingContract?: DataContractEntity;
    open: boolean;
  }>(),
  {
    columns: () => [],
    entityFqn: undefined,
    entityId: undefined,
    entityName: undefined,
    existingContract: undefined,
  }
);

const emit = defineEmits<{
  saved: [];
  "update:open": [value: boolean];
}>();

const sections: Array<{
  description: string;
  icon: Component;
  label: string;
  value: ContractSection;
}> = [
  {
    description: "为数据资产指定期望的契约",
    icon: FileTextIcon,
    label: "契约详情",
    value: "details",
  },
  {
    description: "使用服务时您同意的规则",
    icon: ScrollTextIcon,
    label: "服务条款",
    value: "terms",
  },
  {
    description: "此资产的预期模式结构",
    icon: Columns3Icon,
    label: "数据模式",
    value: "schema",
  },
  {
    description: "业务语义和文档要求",
    icon: SparklesIcon,
    label: "语义",
    value: "semantics",
  },
  {
    description: "安全和访问策略期望",
    icon: ShieldCheckIcon,
    label: "安全",
    value: "security",
  },
  {
    description: "数据质量测试和断言",
    icon: FileCheck2Icon,
    label: "质控",
    value: "quality",
  },
  {
    description: "服务级别协议期望",
    icon: GaugeIcon,
    label: "SLA",
    value: "sla",
  },
];

const refreshFrequencyUnitOptions = optionsFromStrings(["hour", "day", "week", "month", "year"]);
const retentionUnitOptions = optionsFromStrings(["day", "week", "month", "year"]);
const maxLatencyUnitOptions = optionsFromStrings(["minute", "hour", "day"]);
const timezoneOptions = optionsFromStrings([
  "GMT+00:00 (Europe/London)",
  "GMT-01:00 (Atlantic/Azores)",
  "GMT+01:00 (Europe/Paris)",
  "GMT-02:00 (Atlantic/South_Georgia)",
  "GMT+02:00 (Europe/Athens)",
  "GMT-02:30 (Atlantic/Newfoundland)",
  "GMT-03:00 (America/Sao Paulo)",
  "GMT+03:00 (Asia/Iran)",
  "GMT+03:00 (Europe/Moscow)",
  "GMT-04:00 (America/Santiago)",
  "GMT+04:00 (Asia/Dubai)",
  "GMT+04:30 (Asia/Afghanistan)",
  "GMT-05:00 (America/New York)",
  "GMT+05:00 (Asia/Karachi)",
  "GMT+05:30 (Asia/Kolkata)",
  "GMT+05:45 (Asia/Nepal)",
  "GMT-06:00 (America/Chicago)",
  "GMT+06:00 (Asia/Dhaka)",
  "GMT+06:00 (Asia/Myanmar)",
  "GMT-07:00 (America/Denver)",
  "GMT+07:00 (Asia/Bangkok)",
  "GMT-08:00 (America/Los Angeles)",
  "GMT+08:00 (Asia/Shanghai)",
  "GMT+08:45 (Australia/Australian Central Western Standard Time)",
  "GMT-09:00 (America/Anchorage)",
  "GMT+09:00 (Asia/Tokyo)",
  "GMT+09:00 (Australia/Adelaide)",
  "GMT-09:30 (Pacific/Marquesas)",
  "GMT+10:00 (Australia/Sydney)",
  "GMT-10:00 (Pacific/Honolulu)",
  "GMT+10:30 (Australia/Lord Howe)",
  "GMT-11:00 (Pacific/Niue)",
  "GMT+11:00 (Pacific/Norfolk)",
  "GMT+12:00 (Pacific/Auckland)",
  "GMT+13:00 (Pacific/Tongatapu)",
  "GMT+14:00 (Pacific/Kiritimati)",
]);

const activeSection = ref<ContractSection>("details");
const saving = ref(false);
const selectedColumnFqns = ref<string[]>([]);
const selectedOwners = ref<EntityReferenceOption[]>([]);
const isEdit = computed(() => Boolean(props.existingContract?.id));
const stringField = (schema: z.ZodTypeAny = z.string()) =>
  z.preprocess((value) => (value == null ? "" : String(value)), schema);

const formSchema = toTypedSchema(
  z
    .object({
      dataClassification: stringField(z.string().max(1000, "数据分类不能超过1000个字符")),
      description: stringField(z.string().max(4000, "描述不能超过4000个字符")),
      name: stringField(
        z
          .string()
          .trim()
          .min(1, "请输入契约名称")
          .max(128, "契约名称不能超过128个字符")
          .refine((value) => normalizeContractName(value) === value, {
            message: "契约名称只能包含字母、数字、下划线、点和短横线",
          })
      ),
      policies: z.array(
        z.object({
          accessPolicy: stringField(z.string().max(256, "访问策略不能超过256个字符")),
          identitiesText: stringField(z.string().max(1000, "身份标识不能超过1000个字符")),
          rowFilters: z.array(
            z.object({
              columnName: stringField(z.string().max(256, "列名不能超过256个字符")),
              valuesText: stringField(z.string().max(1000, "行过滤值不能超过1000个字符")),
            })
          ),
        })
      ),
      semantics: z.array(
        z.object({
          description: stringField(
            z.string().trim().min(1, "请输入规则描述").max(1000, "规则描述不能超过1000个字符")
          ),
          enabled: z.boolean(),
          jsonTree: stringField(
            z.string().max(12000, "规则回显数据不能超过12000个字符")
          ).optional(),
          name: stringField(
            z.string().trim().min(1, "请输入规则名称").max(128, "规则名称不能超过128个字符")
          ),
          rule: stringField(
            z
              .string()
              .trim()
              .min(1, "请输入规则 JSON")
              .max(8000, "规则 JSON 不能超过8000个字符")
              .refine((value) => value !== "{}" && value !== '""', {
                message: "请输入有效的规则 JSON",
              })
          ),
        })
      ),
      sla: z.object({
        availabilityTime: stringField(z.string().max(32, "可用时间不能超过32个字符")),
        columnName: stringField(z.string().max(256, "关联字段不能超过256个字符")),
        maxLatencyUnit: stringField(z.string().min(1, "请选择最大延迟单位")),
        maxLatencyValue: stringField(z.string().min(1, "请输入最大延迟值")),
        refreshFrequencyInterval: stringField(z.string().min(1, "请输入刷新频率间隔")),
        refreshFrequencyUnit: stringField(z.string().min(1, "请选择刷新频率单位")),
        retentionPeriod: stringField(z.string().min(1, "请输入保留周期")),
        retentionUnit: stringField(z.string().min(1, "请选择保留单位")),
        timezone: stringField(z.string().max(128, "时区不能超过128个字符")),
      }),
      termsOfUse: stringField(z.string().max(10000, "服务条款不能超过10000个字符")),
    })
    .superRefine((values, context) => {
      validateNonNegativeNumber(
        values.sla.refreshFrequencyInterval,
        ["sla", "refreshFrequencyInterval"],
        context
      );
      validateNonNegativeNumber(values.sla.maxLatencyValue, ["sla", "maxLatencyValue"], context);
      validateNonNegativeNumber(values.sla.retentionPeriod, ["sla", "retentionPeriod"], context);
    })
);

const { handleSubmit, resetForm, setFieldValue, values } = useForm<ContractFormValues>({
  initialValues: defaultFormValues(),
  keepValuesOnUnmount: true,
  validationSchema: formSchema,
});

const {
  fields: policyFields,
  push: pushPolicy,
  remove: removePolicy,
} = useFieldArray<ContractFormValues["policies"][number]>("policies");

const selectedQualityIds = ref<string[]>([]);
const selectedQualityTestCaseMap = shallowRef(new Map<string, TestCase>());
const qualityReferenceMap = shallowRef(new Map<string, SettingsEntityReference>());
const entityColumns = computed(() => columnsToContractColumns(props.columns));
const currentColumnOptions = computed(() => flattenColumns(entityColumns.value));
const removedContractColumnOptions = computed(() => {
  const contractRows = flattenColumns(props.existingContract?.schema ?? []);
  return contractRows.filter(
    (row) => !currentColumnOptions.value.some((current) => isSameColumn(current.column, row.column))
  );
});
const flatColumnOptions = computed(() =>
  uniqueColumnOptions([...removedContractColumnOptions.value, ...currentColumnOptions.value])
);
const columnSelectOptions = computed<SelectOption[]>(() =>
  flatColumnOptions.value.map((item) => ({
    label: item.column.name,
    value: item.column.name,
  }))
);
const rowFilterColumnOptions = computed<SelectOption[]>(() =>
  flatColumnOptions.value.map((item) => ({
    label: item.column.name,
    value: item.column.fullyQualifiedName || item.column.name,
  }))
);
const qualityEntityLink = computed(() =>
  props.entityType === "table" && (props.entityFqn || props.entityName)
    ? generateEntityLink(props.entityFqn || props.entityName || "")
    : ""
);
const schemaHeaderChecked = computed<boolean | "indeterminate">(() => {
  if (flatColumnOptions.value.length === 0) {
    return false;
  }

  const selected = new Set(selectedColumnFqns.value);
  const selectedCount = flatColumnOptions.value.filter((item) => selected.has(item.key)).length;

  if (selectedCount === 0) {
    return false;
  }

  return selectedCount === flatColumnOptions.value.length ? true : "indeterminate";
});
const selectedSchema = computed<DataContractColumn[]>(() => {
  const selected = new Set(selectedColumnFqns.value);
  return flatColumnOptions.value
    .filter((item) => selected.has(item.key))
    .map((item) => item.column)
    .filter(
      (column, index, rows) => rows.findIndex((item) => isSameColumn(item, column)) === index
    );
});

watch(
  () => props.open,
  (open) => {
    if (open) {
      resetDialog();
    }
  }
);

const onSubmit = handleSubmit(async (formValues) => {
  if (saving.value) {
    return;
  }
  saving.value = true;
  try {
    const payload = buildPayload(formValues);
    if (isEdit.value && props.existingContract?.id) {
      const patch = buildContractPatch(props.existingContract, payload);
      if (patch.length) {
        await metadataClient.api.database.updateContract(props.existingContract.id, patch);
      }
      toast.success("数据契约已更新");
    } else {
      await metadataClient.api.database.createContract(payload);
      toast.success("数据契约已创建");
    }
    emit("saved");
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "数据契约保存失败");
  } finally {
    saving.value = false;
  }
});

function defaultFormValues(): ContractFormValues {
  const name = normalizeContractName(`${props.entityName || "data"}_contract`);
  return {
    dataClassification: "",
    description: "",
    name,
    policies: [defaultPolicy()],
    semantics: [],
    sla: {
      availabilityTime: "",
      columnName: "",
      maxLatencyUnit: "",
      maxLatencyValue: "",
      refreshFrequencyInterval: "",
      refreshFrequencyUnit: "",
      retentionPeriod: "",
      retentionUnit: "",
      timezone: "",
    },
    termsOfUse: "",
  };
}

function resetDialog() {
  activeSection.value = "details";
  const nextValues = isEdit.value
    ? contractToFormValues(props.existingContract)
    : defaultFormValues();
  resetForm({ values: nextValues });
  selectedColumnFqns.value = isEdit.value
    ? selectedKeysFromContract(props.existingContract)
    : flatColumnOptions.value.map((column) => column.key);
  selectedOwners.value = optionsFromReferences(props.existingContract?.owners);
  resetQualitySelection(props.existingContract);
}

function handleOpenChange(nextOpen: boolean) {
  if (!nextOpen && saving.value) {
    return;
  }
  emit("update:open", nextOpen);
}

function buildPayload(formValues: ContractFormValues): CreateDataContractRequest {
  if (!props.entityId) {
    throw new Error("缺少实体 ID，无法创建数据契约");
  }
  const compactedPolicies = compactPolicies(
    formValues.policies.map<DataContractPolicy>((policy) => ({
      accessPolicy: policy.accessPolicy.trim(),
      identities: splitCsv(policy.identitiesText),
      rowFilters: policy.rowFilters
        .map((filter) => ({
          columnName: filter.columnName.trim() || undefined,
          values: splitCsv(filter.valuesText),
        }))
        .filter((filter) => filter.columnName && filter.values.length),
    }))
  );
  const compactedSemantics = compactSemantics(
    formValues.semantics.map<DataContractSemanticsRule>((rule) => ({
      description: rule.description.trim() || undefined,
      enabled: rule.enabled,
      jsonTree: rule.jsonTree?.trim() || undefined,
      name: rule.name.trim() || undefined,
      rule: rule.rule.trim() || undefined,
    }))
  );
  const qualityExpectations = buildQualityExpectations();
  const security = buildSecurity(formValues, compactedPolicies);
  const owners = referencesFromOptions(selectedOwners.value) ?? (isEdit.value ? [] : undefined);

  const payload = sanitizeCreateContract({
    description: formValues.description.trim() || undefined,
    displayName: formValues.name.trim(),
    entity: {
      id: props.entityId,
      type: props.entityType,
    },
    entityStatus: props.existingContract?.entityStatus || "Approved",
    name: formValues.name.trim(),
    owners,
    qualityExpectations: qualityExpectations.length ? qualityExpectations : undefined,
    schema: selectedSchema.value.length ? selectedSchema.value : undefined,
    security,
    semantics: compactedSemantics.length ? compactedSemantics : undefined,
    sla: buildSla(formValues.sla),
    termsOfUse: formValues.termsOfUse.trim() || undefined,
  });

  if (isEdit.value) {
    payload.description = formValues.description.trim();
    payload.termsOfUse = formValues.termsOfUse.trim();
  }
  if (isEdit.value && props.existingContract?.security && !security) {
    payload.security = {};
  }
  if (
    isEdit.value &&
    props.existingContract?.qualityExpectations?.length &&
    qualityExpectations.length === 0
  ) {
    payload.qualityExpectations = [];
  }
  if (isEdit.value && selectedOwners.value.length === 0) {
    payload.owners = [];
  }

  return payload;
}

function buildSla(value: ContractFormValues["sla"]): DataContractSla | undefined {
  const result: DataContractSla = {};
  if (value.availabilityTime.trim()) {
    result.availabilityTime = value.availabilityTime.trim();
  }
  if (value.columnName.trim()) {
    result.columnName = value.columnName.trim();
  }
  if (value.timezone.trim()) {
    result.timezone = value.timezone.trim();
  }
  if (value.maxLatencyUnit && value.maxLatencyValue) {
    result.maxLatency = {
      unit: value.maxLatencyUnit,
      value: Number(value.maxLatencyValue),
    };
  }
  if (value.refreshFrequencyUnit && value.refreshFrequencyInterval) {
    result.refreshFrequency = {
      interval: Number(value.refreshFrequencyInterval),
      unit: value.refreshFrequencyUnit,
    };
  }
  if (value.retentionUnit && value.retentionPeriod) {
    result.retention = {
      period: Number(value.retentionPeriod),
      unit: value.retentionUnit,
    };
  }
  return Object.keys(result).length ? result : undefined;
}

function buildSecurity(formValues: ContractFormValues, policies: DataContractPolicy[]) {
  const dataClassification = formValues.dataClassification.trim();
  if (!dataClassification && policies.length === 0) {
    return undefined;
  }

  return {
    dataClassification: dataClassification || undefined,
    policies: policies.length ? policies : undefined,
  };
}

function buildQualityExpectations(): SettingsEntityReference[] {
  return selectedQualityIds.value
    .map((id) => {
      const selected = selectedQualityTestCaseMap.value.get(id);
      if (selected) {
        return {
          description: selected.description,
          displayName: selected.displayName,
          fullyQualifiedName: selected.fullyQualifiedName,
          id: selected.id,
          name: selected.name,
          type: "testCase",
        };
      }

      return qualityReferenceMap.value.get(id);
    })
    .filter((item): item is SettingsEntityReference =>
      Boolean(item?.id || item?.name || item?.fullyQualifiedName)
    );
}

function resetQualitySelection(contract?: DataContractEntity) {
  const references = contract?.qualityExpectations ?? [];
  const nextReferenceMap = new Map<string, SettingsEntityReference>();
  const nextTestCaseMap = new Map<string, TestCase>();
  const nextIds: string[] = [];

  for (const reference of references) {
    const id = reference.id || reference.fullyQualifiedName || reference.name;
    if (!id) {
      continue;
    }
    nextIds.push(id);
    nextReferenceMap.set(id, reference);
    nextTestCaseMap.set(id, {
      description: reference.description,
      displayName: reference.displayName,
      fullyQualifiedName: reference.fullyQualifiedName,
      id: reference.id,
      name: reference.name || reference.displayName || id,
    });
  }

  selectedQualityIds.value = nextIds;
  qualityReferenceMap.value = nextReferenceMap;
  selectedQualityTestCaseMap.value = nextTestCaseMap;
}

function setSelectedQualityIds(ids: string[]) {
  selectedQualityIds.value = ids;
}

function setSelectedQualityTestCaseMap(value: Map<string, TestCase>) {
  selectedQualityTestCaseMap.value = value;
}

function contractToFormValues(contract: DataContractEntity | undefined): ContractFormValues {
  if (!contract) {
    return defaultFormValues();
  }

  return {
    dataClassification: contract.security?.dataClassification ?? "",
    description: contract.description ?? "",
    name: contract.name ?? defaultFormValues().name,
    policies: contract.security?.policies?.map((policy) => ({
      accessPolicy: policy.accessPolicy ?? "",
      identitiesText: policy.identities?.join(", ") ?? "",
      rowFilters: policy.rowFilters?.length
        ? policy.rowFilters.map((filter) => ({
            columnName: filter.columnName ?? "",
            valuesText: filter.values?.join(", ") ?? "",
          }))
        : [defaultRowFilter()],
    })) ?? [defaultPolicy()],
    semantics:
      contract.semantics?.map((rule) => ({
        description: rule.description ?? "",
        enabled: rule.enabled ?? true,
        jsonTree: rule.jsonTree,
        name: rule.name ?? "",
        rule: rule.rule ?? "",
      })) ?? [],
    sla: {
      availabilityTime: contract.sla?.availabilityTime ?? "",
      columnName: contract.sla?.columnName ?? "",
      maxLatencyUnit: contract.sla?.maxLatency?.unit ?? "",
      maxLatencyValue:
        contract.sla?.maxLatency?.value === undefined ? "" : String(contract.sla.maxLatency.value),
      refreshFrequencyInterval:
        contract.sla?.refreshFrequency?.interval === undefined
          ? ""
          : String(contract.sla.refreshFrequency.interval),
      refreshFrequencyUnit: contract.sla?.refreshFrequency?.unit ?? "",
      retentionPeriod:
        contract.sla?.retention?.period === undefined ? "" : String(contract.sla.retention.period),
      retentionUnit: contract.sla?.retention?.unit ?? "",
      timezone: contract.sla?.timezone ?? "",
    },
    termsOfUse: termsOfUseText(contract.termsOfUse),
  };
}

function selectedKeysFromContract(contract: DataContractEntity | undefined) {
  const available = flatColumnOptions.value;
  return flattenColumns(contract?.schema ?? [])
    .map((item) => {
      const key = item.column.fullyQualifiedName || item.column.name;
      return (
        available.find((option) => option.key === key || isSameColumn(option.column, item.column))
          ?.key ?? ""
      );
    })
    .filter(Boolean);
}

function termsOfUseText(value: DataContractEntity["termsOfUse"]) {
  if (!value) {
    return "";
  }
  return typeof value === "string" ? value : (value.content ?? "");
}

function semanticRulesValue(value: unknown): ContractSemanticRuleFormValue[] {
  return Array.isArray(value)
    ? value.map((rule) => ({
        description: String(rule?.description ?? ""),
        enabled: rule?.enabled !== false,
        jsonTree: rule?.jsonTree ? String(rule.jsonTree) : undefined,
        name: String(rule?.name ?? ""),
        rule: String(rule?.rule ?? ""),
      }))
    : [];
}

function flattenColumns(columns: DataContractColumn[]) {
  const rows: Array<{
    column: DataContractColumn;
    key: string;
    level: number;
  }> = [];
  const visit = (items: DataContractColumn[], level = 0) => {
    items.forEach((column) => {
      rows.push({
        column,
        key: column.fullyQualifiedName || column.name,
        level,
      });
      visit(column.children ?? [], level + 1);
    });
  };
  visit(columns);
  return rows;
}

function uniqueColumnOptions(
  rows: Array<{
    column: DataContractColumn;
    key: string;
    level: number;
  }>
) {
  const result: typeof rows = [];
  for (const row of rows) {
    if (!result.some((item) => isSameColumn(item.column, row.column))) {
      result.push(row);
    }
  }

  return result;
}

function isSameColumn(left: DataContractColumn, right: DataContractColumn) {
  const leftFqn = left.fullyQualifiedName;
  const rightFqn = right.fullyQualifiedName;
  if (leftFqn && rightFqn) {
    return leftFqn === rightFqn;
  }

  return left.name === right.name;
}

function toggleColumn(key: string, checked: boolean) {
  const selected = new Set(selectedColumnFqns.value);
  if (checked) {
    selected.add(key);
  } else {
    selected.delete(key);
  }
  selectedColumnFqns.value = [...selected];
}

function toggleAllColumns(checked: boolean | "indeterminate") {
  if (checked === true) {
    selectedColumnFqns.value = flatColumnOptions.value.map((item) => item.key);
    return;
  }
  selectedColumnFqns.value = [];
}

function addPolicy() {
  pushPolicy(defaultPolicy());
}

function addRowFilter(policyIndex: number) {
  const nextPolicies = values.policies.map((policy) => ({
    ...policy,
    rowFilters: [...policy.rowFilters],
  }));
  const policy = nextPolicies[policyIndex];
  if (!policy) {
    return;
  }
  policy.rowFilters.push(defaultRowFilter());
  setFieldValue("policies", nextPolicies);
}

function removeRowFilter(policyIndex: number, filterIndex: number) {
  const nextPolicies = values.policies.map((policy) => ({
    ...policy,
    rowFilters: [...policy.rowFilters],
  }));
  const policy = nextPolicies[policyIndex];
  if (!policy) {
    return;
  }
  policy.rowFilters.splice(filterIndex, 1);
  setFieldValue("policies", nextPolicies);
}

function defaultPolicy(): ContractFormValues["policies"][number] {
  return {
    accessPolicy: "",
    identitiesText: "",
    rowFilters: [defaultRowFilter()],
  };
}

function defaultRowFilter(): ContractFormValues["policies"][number]["rowFilters"][number] {
  return {
    columnName: "",
    valuesText: "",
  };
}

function optionsFromStrings(values: string[]): SelectOption[] {
  return values.map((value) => ({ label: value, value }));
}

function optionFromValue<T extends string>(value: unknown, options: SelectOption<T>[]) {
  return options.find((option) => option.value === value) ?? null;
}

function singleOptionValue<T extends string>(option: SelectOption<T> | SelectOption<T>[] | null) {
  return Array.isArray(option) ? undefined : option?.value;
}

function validateNonNegativeNumber(
  value: string,
  path: Array<string | number>,
  context: z.RefinementCtx
) {
  if (!value) {
    return;
  }
  const numberValue = Number(value);
  if (!Number.isFinite(numberValue) || numberValue < 0) {
    context.addIssue({
      code: "custom",
      message: "请输入大于等于 0 的数字",
      path,
    });
  }
}
</script>
