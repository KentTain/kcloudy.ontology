<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { Select } from "@/components";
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
import { Switch } from "@/components/ui/switch";
import { type DatabaseEntity, type DatabaseSchemaEntity, metadataClient } from "@/ontology/api/om";
import { databaseDisplayName } from "./database-details/database-detail-types";
import { databaseSchemaDisplayName } from "./database-schema-details/database-schema-detail-types";

const urlPlaceholder = "https://...";

type ProfileSampleType = "PERCENTAGE" | "ROWS";
type StorageMode = "none" | "storage";
type StorageProvider = "openmetadata" | "aws";
type ProfilerEntityType = "database" | "databaseSchema";
type ProfilerEntity = DatabaseEntity | DatabaseSchemaEntity;

interface ProfilerSettingsFormValues {
  assumeRoleArn: string;
  assumeRoleSessionName: string;
  assumeRoleSourceIdentity: string;
  awsAccessKeyId: string;
  awsRegion: string;
  awsSecretAccessKey: string;
  awsSessionToken: string;
  bucketName: string;
  endPointURL: string;
  overwriteData: boolean;
  prefix: string;
  profileName: string;
  profileSample: number;
  profileSampleType: ProfileSampleType;
  sampleDataCount: number;
  storageMode: StorageMode;
  storageProvider: StorageProvider;
}

interface SelectOption {
  label: string;
  value: string;
}

const props = defineProps<{
  entity?: ProfilerEntity;
  entityType: ProfilerEntityType;
  open: boolean;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [config: Record<string, unknown>];
}>();

const requiredNumber = (_message: string) =>
  z.preprocess(
    (value) => (value === "" || value === null || value === undefined ? undefined : Number(value)),
    z.number()
  );

const requiredInteger = (_message: string, integerMessage: string) =>
  z.preprocess(
    (value) => (value === "" || value === null || value === undefined ? undefined : Number(value)),
    z.number().int(integerMessage)
  );

const formSchema = toTypedSchema(
  z
    .object({
      assumeRoleArn: z.string().trim().default(""),
      assumeRoleSessionName: z.string().trim().default("OpenMetadataSession"),
      assumeRoleSourceIdentity: z.string().trim().default(""),
      awsAccessKeyId: z.string().trim().default(""),
      awsRegion: z.string().trim().default(""),
      awsSecretAccessKey: z.string().default(""),
      awsSessionToken: z.string().trim().default(""),
      bucketName: z.string().trim().default(""),
      endPointURL: z.string().trim().default(""),
      overwriteData: z.boolean().default(true),
      prefix: z.string().trim().default(""),
      profileName: z.string().trim().default(""),
      profileSample: requiredNumber("请输入采样值"),
      profileSampleType: z.enum(["PERCENTAGE", "ROWS"]),
      sampleDataCount: requiredInteger("请输入样本数据行数", "样本数据行数必须是整数").refine(
        (value) => value >= 0,
        {
          message: "样本数据行数不能小于0",
        }
      ),
      storageMode: z.enum(["none", "storage"]),
      storageProvider: z.enum(["openmetadata", "aws"]),
    })
    .superRefine((values, ctx) => {
      if (values.profileSampleType === "PERCENTAGE") {
        if (values.profileSample < 1 || values.profileSample > 100) {
          ctx.addIssue({
            code: z.ZodIssueCode.custom,
            message: "百分比采样值必须在 1 到 100 之间",
            path: ["profileSample"],
          });
        }
      } else if (!Number.isInteger(values.profileSample) || values.profileSample < 1) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message: "行数采样值必须是大于等于 1 的整数",
          path: ["profileSample"],
        });
      }

      if (values.storageMode === "storage" && values.storageProvider === "aws") {
        if (!values.awsRegion.trim()) {
          ctx.addIssue({
            code: z.ZodIssueCode.custom,
            message: "AWS Region 为必填项",
            path: ["awsRegion"],
          });
        }
      }
    })
);

const loading = ref(false);
const saving = ref(false);
const title = computed(() => {
  if (!props.entity) {
    return "分析器设置";
  }
  const displayName =
    props.entityType === "database"
      ? databaseDisplayName(props.entity)
      : databaseSchemaDisplayName(props.entity);
  return `分析器设置 - ${displayName}`;
});

const profileSampleTypeOptions: SelectOption[] = [
  { label: "百分比", value: "PERCENTAGE" },
  { label: "行数", value: "ROWS" },
];
const storageModeOptions: SelectOption[] = [
  { label: "配置样本数据存储", value: "storage" },
  { label: "不配置样本数据存储", value: "none" },
];
const storageProviderOptions: SelectOption[] = [
  { label: "AWS", value: "aws" },
  { label: "OpenMetadata", value: "openmetadata" },
];

const { handleSubmit, resetForm, values } = useForm<ProfilerSettingsFormValues>({
  initialValues: emptyValues(),
  validationSchema: formSchema,
});

watch(
  () => [props.open, props.entity?.id, props.entityType] as const,
  ([open]) => {
    if (!open) {
      return;
    }
    void loadProfilerConfig();
  }
);

const onSubmit = handleSubmit(
  async (formValues) => {
    const id = props.entity?.id;
    if (!id || saving.value) {
      return;
    }

    saving.value = true;
    try {
      const saved = await updateProfilerConfig(id, buildProfilerConfig(formValues));
      toast.success("分析器设置已更新");
      emit("saved", saved);
      emit("update:open", false);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      saving.value = false;
    }
  },
  () => {
    toast.warning("请检查必填项和格式错误");
  }
);

async function loadProfilerConfig() {
  const id = props.entity?.id;
  if (!id) {
    resetForm({ values: emptyValues() });
    return;
  }

  loading.value = true;
  try {
    const config = await getProfilerConfig(id);
    resetForm({ values: valuesFromProfilerConfig(config) });
  } catch (error) {
    resetForm({
      values: valuesFromProfilerConfig(localProfilerConfig()),
    });
    toast.error(error instanceof Error ? error.message : "分析器设置加载失败");
  } finally {
    loading.value = false;
  }
}

function handleOpenChange(nextOpen: boolean) {
  if (!nextOpen && saving.value) {
    return;
  }
  emit("update:open", nextOpen);
}

async function getProfilerConfig(id: string) {
  if (props.entityType === "database") {
    return metadataClient.api.database.getDatabaseProfilerConfig(id);
  }
  return metadataClient.api.database.getDatabaseSchemaProfilerConfig(id);
}

async function updateProfilerConfig(id: string, config: Record<string, unknown>) {
  if (props.entityType === "database") {
    return metadataClient.api.database.updateDatabaseProfilerConfig(id, config);
  }
  return metadataClient.api.database.updateDatabaseSchemaProfilerConfig(id, config);
}

function localProfilerConfig() {
  return props.entityType === "database"
    ? (props.entity as DatabaseEntity | undefined)?.databaseProfilerConfig
    : (props.entity as DatabaseSchemaEntity | undefined)?.databaseSchemaProfilerConfig;
}

function emptyValues(): ProfilerSettingsFormValues {
  return {
    assumeRoleArn: "",
    assumeRoleSessionName: "OpenMetadataSession",
    assumeRoleSourceIdentity: "",
    awsAccessKeyId: "",
    awsRegion: "",
    awsSecretAccessKey: "",
    awsSessionToken: "",
    bucketName: "",
    endPointURL: "",
    overwriteData: true,
    prefix: "",
    profileName: "",
    profileSample: 100,
    profileSampleType: "PERCENTAGE",
    sampleDataCount: 50,
    storageMode: "none",
    storageProvider: "openmetadata",
  };
}

function valuesFromProfilerConfig(config?: Record<string, unknown>): ProfilerSettingsFormValues {
  const defaults = emptyValues();
  const root = asRecord(config);
  const profileSampleConfig = asRecord(root.profileSampleConfig);
  const sampleConfig = asRecord(profileSampleConfig.config);
  const sampleDataStorageConfig = asRecord(root.sampleDataStorageConfig);
  const storageConfig = asRecord(sampleDataStorageConfig.config);
  const awsConfig = asRecord(storageConfig.storageConfig);
  const hasStorageConfig = Object.keys(storageConfig).length > 0;
  const hasAwsConfig = Object.keys(awsConfig).some((key) => key.startsWith("aws"));

  return {
    ...defaults,
    assumeRoleArn: stringValue(awsConfig.assumeRoleArn),
    assumeRoleSessionName:
      stringValue(awsConfig.assumeRoleSessionName) || defaults.assumeRoleSessionName,
    assumeRoleSourceIdentity: stringValue(awsConfig.assumeRoleSourceIdentity),
    awsAccessKeyId: stringValue(awsConfig.awsAccessKeyId),
    awsRegion: stringValue(awsConfig.awsRegion),
    awsSecretAccessKey: stringValue(awsConfig.awsSecretAccessKey),
    awsSessionToken: stringValue(awsConfig.awsSessionToken),
    bucketName: stringValue(storageConfig.bucketName),
    endPointURL: stringValue(awsConfig.endPointURL),
    overwriteData:
      typeof storageConfig.overwriteData === "boolean"
        ? storageConfig.overwriteData
        : defaults.overwriteData,
    prefix: stringValue(storageConfig.prefix),
    profileName: stringValue(awsConfig.profileName),
    profileSample: numberValue(sampleConfig.profileSample, defaults.profileSample),
    profileSampleType: sampleConfig.profileSampleType === "ROWS" ? "ROWS" : "PERCENTAGE",
    sampleDataCount: numberValue(root.sampleDataCount, defaults.sampleDataCount),
    storageMode: hasStorageConfig ? "storage" : "none",
    storageProvider: hasAwsConfig ? "aws" : "openmetadata",
  };
}

function buildProfilerConfig(values: ProfilerSettingsFormValues) {
  const config: Record<string, unknown> = {
    profileSampleConfig: {
      config: {
        profileSample: values.profileSample,
        profileSampleType: values.profileSampleType,
      },
      sampleConfigType: "STATIC",
    },
    sampleDataCount: values.sampleDataCount,
  };

  if (values.storageMode === "storage") {
    config.sampleDataStorageConfig = {
      config: {
        bucketName: values.bucketName.trim(),
        overwriteData: values.overwriteData,
        prefix: values.prefix.trim(),
        storageConfig: values.storageProvider === "aws" ? awsStorageConfig(values) : {},
      },
    };
  } else {
    config.sampleDataStorageConfig = { config: {} };
  }

  return config;
}

function awsStorageConfig(values: ProfilerSettingsFormValues) {
  return compactRecord({
    assumeRoleArn: values.assumeRoleArn.trim(),
    assumeRoleSessionName: values.assumeRoleSessionName.trim() || "OpenMetadataSession",
    assumeRoleSourceIdentity: values.assumeRoleSourceIdentity.trim(),
    awsAccessKeyId: values.awsAccessKeyId.trim(),
    awsRegion: values.awsRegion.trim(),
    awsSecretAccessKey: values.awsSecretAccessKey,
    awsSessionToken: values.awsSessionToken.trim(),
    endPointURL: values.endPointURL.trim(),
    profileName: values.profileName.trim(),
  });
}

function compactRecord(record: Record<string, unknown>) {
  return Object.fromEntries(Object.entries(record).filter(([, value]) => value !== ""));
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function stringValue(value: unknown) {
  return typeof value === "string" ? value : "";
}

function numberValue(value: unknown, fallback: number) {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-3xl flex-col gap-0 p-0 sm:max-w-3xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>配置数据剖析采样、样本数据行数以及样本数据存储方式。</DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="database-profiler-settings-form" @submit.prevent="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="flex min-h-64 items-center justify-center" v-if="loading">
            <Loader2Icon class="size-5 animate-spin text-muted-foreground" />
          </div>

          <div class="grid gap-5" v-else>
            <div class="grid gap-4 md:grid-cols-2 items-start">
              <FormField name="profileSampleType" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel><span class="text-destructive">*</span> 采样类型</FormLabel>
                  <FormControl>
                    <Select
                      placeholder="选择采样类型"
                      trigger-class="w-full"
                      :disabled="saving"
                      :model-value="value"
                      :options="profileSampleTypeOptions"
                      :searchable="false"
                      @update:model-value="(next) => handleChange(next)" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="profileSample" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel><span class="text-destructive">*</span> {{ values.profileSampleType === "ROWS" ? "采样行数" : "采样百分比" }}</FormLabel>
                  <FormControl>
                    <Input
                      v-bind="componentField"
                      type="number"
                      :disabled="saving"
                      :max="values.profileSampleType === 'PERCENTAGE' ? 100 : undefined"
                      :min="values.profileSampleType === 'ROWS' ? 1 : 1"
                      :placeholder="values.profileSampleType === 'ROWS' ? '请输入采样行数' : '请输入 1-100 的百分比'"
                      :step="values.profileSampleType === 'ROWS' ? 1 : 0.01" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <FormField name="sampleDataCount" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel><span class="text-destructive">*</span> 样本数据行数</FormLabel>
                <FormControl>
                  <Input v-bind="componentField" min="0" placeholder="请输入生成样本数据的行数" step="1" type="number" :disabled="saving" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <div class="grid gap-4">
              <FormField name="storageMode" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel><span class="text-destructive">*</span> 样本数据存储</FormLabel>
                  <FormControl>
                    <Select
                      placeholder="选择样本数据存储方式"
                      trigger-class="w-full"
                      :disabled="saving"
                      :model-value="value"
                      :options="storageModeOptions"
                      :searchable="false"
                      @update:model-value="(next) => handleChange(next)" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <div class="grid gap-4" v-if="values.storageMode === 'storage'">
                <div class="grid gap-4 md:grid-cols-2 items-start">
                  <FormField name="bucketName" v-slot="{ componentField }" :validate-on-blur="false">
                    <FormItem>
                      <FormLabel>Bucket Name</FormLabel>
                      <FormControl>
                        <Input v-bind="componentField" placeholder="请输入 Bucket 名称" :disabled="saving" />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  </FormField>

                  <FormField name="prefix" v-slot="{ componentField }" :validate-on-blur="false">
                    <FormItem>
                      <FormLabel>Prefix</FormLabel>
                      <FormControl>
                        <Input v-bind="componentField" placeholder="请输入存储前缀" :disabled="saving" />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  </FormField>
                </div>

                <FormField name="overwriteData" v-slot="{ value, handleChange }" :validate-on-blur="false">
                  <FormItem class="flex flex-row items-center justify-between gap-4 rounded-md border px-3 py-2">
                    <div class="grid gap-1">
                      <FormLabel>覆盖样本数据</FormLabel>
                      <p class="text-xs text-muted-foreground">开启后使用单个 parquet 文件保存样本数据，否则按日期生成新文件。</p>
                    </div>
                    <FormControl>
                      <Switch :disabled="saving" :model-value="value" @update:model-value="(next) => handleChange(next === true)" />
                    </FormControl>
                  </FormItem>
                </FormField>

                <FormField name="storageProvider" v-slot="{ value, handleChange }" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel><span class="text-destructive">*</span> Storage Config</FormLabel>
                    <FormControl>
                      <Select
                        placeholder="选择存储配置"
                        trigger-class="w-full"
                        :disabled="saving"
                        :model-value="value"
                        :options="storageProviderOptions"
                        :searchable="false"
                        @update:model-value="(next) => handleChange(next)" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>

                <div class="grid gap-4" v-if="values.storageProvider === 'aws'">
                  <div class="grid gap-4 md:grid-cols-2 items-start">
                    <FormField name="awsAccessKeyId" v-slot="{ componentField }" :validate-on-blur="false">
                      <FormItem>
                        <FormLabel>AWS Access Key ID</FormLabel>
                        <FormControl>
                          <Input v-bind="componentField" :disabled="saving" />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    </FormField>

                    <FormField name="awsSecretAccessKey" v-slot="{ componentField }" :validate-on-blur="false">
                      <FormItem>
                        <FormLabel>AWS Secret Access Key</FormLabel>
                        <FormControl>
                          <Input v-bind="componentField" type="password" :disabled="saving" />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    </FormField>

                    <FormField name="awsRegion" v-slot="{ componentField }" :validate-on-blur="false">
                      <FormItem>
                        <FormLabel><span class="text-destructive">*</span> AWS Region</FormLabel>
                        <FormControl>
                          <Input v-bind="componentField" placeholder="例如 us-east-1" :disabled="saving" />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    </FormField>

                    <FormField name="awsSessionToken" v-slot="{ componentField }" :validate-on-blur="false">
                      <FormItem>
                        <FormLabel>AWS Session Token</FormLabel>
                        <FormControl>
                          <Input v-bind="componentField" :disabled="saving" />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    </FormField>

                    <FormField name="endPointURL" v-slot="{ componentField }" :validate-on-blur="false">
                      <FormItem>
                        <FormLabel>Endpoint URL</FormLabel>
                        <FormControl>
                          <Input v-bind="componentField" :placeholder="urlPlaceholder" :disabled="saving" />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    </FormField>

                    <FormField name="profileName" v-slot="{ componentField }" :validate-on-blur="false">
                      <FormItem>
                        <FormLabel>Profile Name</FormLabel>
                        <FormControl>
                          <Input v-bind="componentField" :disabled="saving" />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    </FormField>

                    <FormField name="assumeRoleArn" v-slot="{ componentField }" :validate-on-blur="false">
                      <FormItem>
                        <FormLabel>Role Arn for Assume Role</FormLabel>
                        <FormControl>
                          <Input v-bind="componentField" :disabled="saving" />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    </FormField>

                    <FormField name="assumeRoleSessionName" v-slot="{ componentField }" :validate-on-blur="false">
                      <FormItem>
                        <FormLabel>Role Session Name</FormLabel>
                        <FormControl>
                          <Input v-bind="componentField" :disabled="saving" />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    </FormField>

                    <FormField name="assumeRoleSourceIdentity" v-slot="{ componentField }" :validate-on-blur="false">
                      <FormItem class="md:col-span-2">
                        <FormLabel>Source Identity for Assume Role</FormLabel>
                        <FormControl>
                          <Input v-bind="componentField" :disabled="saving" />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    </FormField>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saving" @click="handleOpenChange(false)"> 取消 </Button>
          <Button type="submit" :disabled="loading || saving || !entity?.id">
            <Loader2Icon class="size-4 animate-spin" v-if="saving" />
            保存
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
