<script setup lang="ts">
/**
 * 连接配置 tab（服务详情系）：连接键值展示与编辑。
 * 敏感键展示前端二次掩码（与后端 service_service.SECRET_KEYS 对齐，
 * 双保险）；编辑走实体 PATCH 通道（D1），仅回写变更键——未变更的
 * 掩码字面量 "******" 不落库。保存后版本递增，抛 refreshed 由详情页重取。
 */
import { Pencil, Plus } from "@lucide/vue";
import { computed, ref } from "vue";

import { Button, Input } from "@/components";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import { type JsonPatchOperation, patchEntityByName } from "@/ontology/api/shared/entityEngine";

/** OM @MaskedField 语义子集（与后端 SECRET_KEYS 对齐） */
const SECRET_KEYS = new Set([
  "password",
  "passphrase",
  "secretToken",
  "accessToken",
  "refreshToken",
  "secretAccessKey",
  "awsAccessKeyId",
  "awsSecretAccessKey",
  "privateKey",
  "apiKey",
  "token",
  "credentials",
]);

const MASK = "******";

const props = defineProps<{
  collection: string;
  fqn: string;
  entity: Record<string, unknown>;
  canEdit: boolean;
}>();

const emit = defineEmits<{ refreshed: [] }>();

const configValues = computed<Record<string, unknown>>(() => {
  const connection = props.entity.connection;
  if (connection && typeof connection === "object" && !Array.isArray(connection)) {
    const config = (connection as Record<string, unknown>).config;
    if (config && typeof config === "object" && !Array.isArray(config)) {
      return config as Record<string, unknown>;
    }
  }
  return {};
});

const entries = computed(() =>
  Object.entries(configValues.value)
    .filter(([, value]) => value !== undefined && value !== null)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([key, value]) => ({ key, value }))
);

const editing = ref(false);
const drafts = ref<Record<string, string>>({});
const newKey = ref("");
const newValue = ref("");
const saving = ref(false);
const errorMessage = ref("");

function isSecret(key: string): boolean {
  return SECRET_KEYS.has(key);
}

function displayValue(key: string, value: unknown): string {
  if (isSecret(key)) return MASK;
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

/** 值解析：结构化 JSON 字面量尝试解析，否则存原始字符串 */
function parseValue(raw: string): unknown {
  const trimmed = raw.trim();
  if (/^[[{"\d-]/.test(trimmed) || ["true", "false", "null"].includes(trimmed)) {
    try {
      return JSON.parse(trimmed);
    } catch {
      return raw;
    }
  }
  return raw;
}

function escapePointer(token: string): string {
  return token.replace(/~/g, "~0").replace(/\//g, "~1");
}

function startEdit() {
  drafts.value = Object.fromEntries(
    Object.entries(configValues.value)
      .filter(([, value]) => value !== undefined && value !== null)
      .map(([key, value]) => [key, typeof value === "string" ? value : JSON.stringify(value)])
  );
  newKey.value = "";
  newValue.value = "";
  errorMessage.value = "";
  editing.value = true;
}

function cancelEdit() {
  editing.value = false;
}

async function saveAll() {
  const operations: JsonPatchOperation[] = [];
  for (const [key, original] of Object.entries(configValues.value)) {
    const draft = drafts.value[key];
    if (draft === undefined || String(draft) === String(original)) continue;
    operations.push({
      op: "add",
      path: `/connection/config/${escapePointer(key)}`,
      value: parseValue(draft),
    });
  }
  const pendingKey = newKey.value.trim();
  if (pendingKey) {
    if (pendingKey in configValues.value) {
      errorMessage.value = `配置键已存在: ${pendingKey}`;
      return;
    }
    if (pendingKey.includes("/")) {
      errorMessage.value = "键名不能包含 '/'";
      return;
    }
    operations.push({
      op: "add",
      path: `/connection/config/${escapePointer(pendingKey)}`,
      value: parseValue(newValue.value),
    });
  }
  if (!operations.length) {
    errorMessage.value = "请先修改配置或新增键值";
    return;
  }
  saving.value = true;
  errorMessage.value = "";
  try {
    if (props.entity.connection) {
      await patchEntityByName(props.collection, props.fqn, operations);
    } else {
      // connection 段缺失时整段写入（PATCH 中间节点不存在会 400）
      const config: Record<string, unknown> = {};
      for (const operation of operations) {
        config[operation.path.split("/").pop() ?? ""] = operation.value;
      }
      await patchEntityByName(props.collection, props.fqn, [
        { op: "add", path: "/connection", value: { config } },
      ]);
    }
    notifySuccess("连接配置已保存");
    editing.value = false;
    emit("refreshed");
  } catch (error) {
    notifyError(getErrorMessage(error, "连接配置保存失败"));
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="connection-tab">
    <div class="flex items-center justify-between border-b px-5 py-3 text-sm font-medium">
      <span>连接配置</span>
      <span class="text-xs font-normal text-muted-foreground">敏感字段掩码回显，保存后实体版本递增</span>
    </div>

    <div class="px-5 py-4">
      <p
        v-if="!entries.length && !editing"
        class="text-sm text-muted-foreground"
        data-testid="connection-config-empty"
      >
        暂无连接配置
      </p>

      <ul v-else class="divide-y text-sm" data-testid="connection-config-list">
        <li
          v-for="entry in entries"
          :key="entry.key"
          class="flex items-start justify-between gap-4 py-2"
          :data-testid="`connection-config-row-${entry.key}`"
        >
          <p class="w-40 shrink-0 pt-1.5 font-medium">{{ entry.key }}</p>
          <Input
            v-if="editing"
            v-model="drafts[entry.key]"
            class="flex-1"
            :type="isSecret(entry.key) ? 'password' : 'text'"
            :data-testid="`connection-config-input-${entry.key}`"
          />
          <p
            v-else
            class="min-w-0 flex-1 break-all pt-1.5 text-right text-muted-foreground"
            :data-testid="`connection-config-value-${entry.key}`"
          >
            {{ displayValue(entry.key, entry.value) }}
          </p>
        </li>
      </ul>

      <!-- 编辑态：新增键值行 -->
      <div v-if="editing" class="mt-4 space-y-2 border-t pt-4">
        <div class="flex items-center gap-2">
          <Input
            v-model="newKey"
            class="w-56"
            placeholder="配置键（如 apiKey）"
            data-testid="connection-key-input"
          />
          <Input
            v-model="newValue"
            class="flex-1"
            placeholder="配置值"
            data-testid="connection-value-input"
          />
        </div>
      </div>

      <div class="mt-4 flex items-center gap-2">
        <template v-if="editing">
          <Button size="sm" :disabled="saving" data-testid="connection-save" @click="saveAll">
            <Plus class="mr-1 h-4 w-4" /> 保存
          </Button>
          <Button variant="outline" size="sm" data-testid="connection-cancel" @click="cancelEdit">
            取消
          </Button>
        </template>
        <Button
          v-else-if="canEdit"
          variant="outline"
          size="sm"
          data-testid="connection-edit"
          @click="startEdit"
        >
          <Pencil class="mr-1 h-4 w-4" /> 编辑
        </Button>
        <span v-if="errorMessage" class="text-xs text-destructive" data-testid="connection-error">
          {{ errorMessage }}
        </span>
      </div>
    </div>
  </div>
</template>
