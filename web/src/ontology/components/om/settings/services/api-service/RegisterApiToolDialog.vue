<script lang="ts" setup>
/**
 * 注册为智能体工具（缺口①：目录资产 → 可执行工具，前端编排通道）
 *
 * 从 apiService 目录详情一键登记到 ai 接口库：URL 复用
 * connection.openAPISchemaConnection.openAPISchemaURL；可选按已治理
 * 集合（apiCollection 名 ↔ OpenAPI tag）收窄导入范围；origin 随
 * import_config 留档双向引用。凭证双轨：ontology 采集凭证不外传
 * （连接 token 对前端脱敏），导入为免鉴权，执行凭证在接口库另行配置。
 */
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon, WrenchIcon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";
import * as z from "zod";

import { importApiTool } from "@/ai/api/apiTool";
import { Button } from "@/components";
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
import { Textarea } from "@/components/ui/textarea";
import type { ServiceEntity } from "@/ontology/api/om";

const props = defineProps<{
  collections: string[];
  open: boolean;
  service: ServiceEntity;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
}>();

const router = useRouter();

/** OpenAPI 规格地址（脱敏后的连接配置中 URL 非secret，可读） */
const schemaUrl = computed(() => {
  const config = props.service.connection?.config as
    | { openAPISchemaConnection?: { openAPISchemaURL?: string } }
    | undefined;
  return config?.openAPISchemaConnection?.openAPISchemaURL || "";
});

/** 服务名 slug 化为工具编码（^[a-z][a-z0-9_-]*$） */
function slugifyCode(name: string): string {
  const slug = name
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "-")
    .replace(/^[^a-z]+/, "")
    .replace(/-{2,}/g, "-");
  return slug || "";
}

const formSchema = toTypedSchema(
  z.object({
    code: z
      .string()
      .min(1, "工具编码不能为空")
      .regex(/^[a-z][a-z0-9_-]*$/, "须以小写字母开头，仅含小写字母/数字/-/_"),
    description: z.string().max(4000, "描述不能超过4000个字符").optional(),
    name: z.string().trim().min(1, "工具名称不能为空").max(128, "名称不能超过128个字符"),
  })
);

const { defineField, handleSubmit, resetForm } = useForm({
  validationSchema: formSchema,
});

const [code] = defineField("code");
const [description] = defineField("description");
const [name] = defineField("name");

const selectedTags = ref<string[]>([]);
const submitting = ref(false);

watch(
  () => props.open,
  (open) => {
    if (!open) {
      return;
    }
    const displayName = props.service.displayName || props.service.name;
    resetForm({
      values: {
        code: slugifyCode(props.service.name),
        description: props.service.description || "",
        name: displayName,
      },
    });
    selectedTags.value = [];
  },
  { immediate: true }
);

function toggleTag(tag: string) {
  selectedTags.value = selectedTags.value.includes(tag)
    ? selectedTags.value.filter((item) => item !== tag)
    : [...selectedTags.value, tag];
}

const canSubmit = computed(
  () => Boolean(schemaUrl.value) && !submitting.value && !props.service.deleted
);

const onSubmit = handleSubmit(async (values) => {
  if (!schemaUrl.value) {
    toast.error("服务连接缺少 openAPISchemaConnection.openAPISchemaURL，无法注册");
    return;
  }
  submitting.value = true;
  try {
    const tool = await importApiTool({
      auth: { auth_type: "none" },
      code: values.code,
      description: values.description || null,
      include_tags: selectedTags.value.length > 0 ? selectedTags.value : null,
      name: values.name,
      origin: {
        module: "ontology",
        service_fqn: props.service.fullyQualifiedName || props.service.name,
      },
      url: schemaUrl.value,
    });
    const toolId = (tool?.data as { id?: string } | undefined)?.id;
    toast.success("已注册到接口库", {
      description: selectedTags.value.length
        ? `按集合收窄导入：${selectedTags.value.join("、")}；凭证可在接口库详情配置`
        : "导入了全部 Action；凭证可在接口库详情配置",
      action: toolId
        ? { label: "前往查看", onClick: () => router.push(`/ai/api-tools/${toolId}`) }
        : undefined,
    });
    emit("update:open", false);
  } catch (error) {
    const axiosError = error as { response?: { data?: { msg?: string } }; message?: string };
    toast.error(axiosError.response?.data?.msg || axiosError.message || "注册失败");
  } finally {
    submitting.value = false;
  }
});
</script>

<template>
  <Dialog :open="props.open" @update:open="emit('update:open', $event)">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle class="flex items-center gap-2">
          <WrenchIcon class="size-4" />
          注册为智能体工具
        </DialogTitle>
        <DialogDescription>
          将该 API 服务登记到 ai 接口库（执行面）：OpenAPI 地址取服务连接配置，导入后可在接口库配置执行凭证。
        </DialogDescription>
      </DialogHeader>

      <div class="space-y-1 rounded-lg border border-dashed px-3 py-2 text-xs text-muted-foreground">
        <div class="break-all">
          <span class="font-medium">规格地址：</span>{{ schemaUrl || "（连接缺少 openAPISchemaURL）" }}
        </div>
      </div>

      <form class="space-y-4" @submit.prevent="onSubmit">
        <FormField name="code">
          <FormItem>
            <FormLabel>工具编码</FormLabel>
            <FormControl>
              <Input data-testid="register-api-tool-code" v-model="code" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField name="name">
          <FormItem>
            <FormLabel>工具名称</FormLabel>
            <FormControl>
              <Input data-testid="register-api-tool-name" v-model="name" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField name="description">
          <FormItem>
            <FormLabel>描述</FormLabel>
            <FormControl>
              <Textarea :rows="2" data-testid="register-api-tool-description" v-model="description" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <div v-if="props.collections.length" class="space-y-2">
          <div class="text-sm font-medium">按集合收窄导入（可选）</div>
          <div class="flex flex-wrap gap-2">
            <Button
              v-for="collection in props.collections"
              :key="collection"
              :data-testid="`register-api-tool-tag-${collection}`"
              :variant="selectedTags.includes(collection) ? 'default' : 'outline'"
              @click="toggleTag(collection)"
              size="sm"
              type="button"
            >
              {{ collection }}
            </Button>
          </div>
          <p class="text-xs text-muted-foreground">
            未选择时导入全部 Action；选择后仅导入归属所选集合（OpenAPI tag）的接口。
          </p>
        </div>

        <DialogFooter>
          <Button :disabled="submitting" type="button" variant="outline" @click="emit('update:open', false)">
            取消
          </Button>
          <Button :disabled="!canSubmit" data-testid="register-api-tool-submit" type="submit">
            <Loader2Icon v-if="submitting" class="mr-1 size-4 animate-spin" />
            注册
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
