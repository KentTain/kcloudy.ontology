<script setup lang="ts">
/**
 * 实体契约 tab（C8）：OM DataContract 只读四区块（schema/semantics/sla/qualityExpectations）
 * + entityStatus / latestResult 徽标；无契约时空态内联创建（套件下拉 + freshness 可选）。
 * table 走 by-entity 检索，dataProduct 走挂接端点（404 归空态）。
 */
import { onMounted, ref } from "vue";

import { Button, Input, Select } from "@/components";
import { confirmAction, notifySuccess } from "@/framework/utils/feedback";
import {
  type ContractCreateBody,
  createContract,
  type DataContract,
  getProductContract,
  listContractsByEntity,
} from "@/ontology/api/quality/contract";
import { listTestSuites } from "@/ontology/api/quality/quality";

const props = defineProps<{
  entityType: string;
  fqn: string;
  entity: { id?: string; name?: string; fullyQualifiedName?: string };
}>();

const emit = defineEmits<(e: "refresh") => void>();

const contract = ref<DataContract | null>(null);
const loading = ref(true);
const errorText = ref("");
const formOpen = ref(false);
const saving = ref(false);
const formName = ref("");
const formDescription = ref("");
const formFreshness = ref("");
const selectedSuiteId = ref("");
const suites = ref<Array<{ id: string; name: string; fullyQualifiedName?: string }>>([]);

async function loadContract() {
  loading.value = true;
  errorText.value = "";
  try {
    if (props.entityType === "dataProduct") {
      contract.value = await getProductContract(props.entity.id ?? "").catch(() => null);
    } else {
      const rows = await listContractsByEntity(props.fqn);
      contract.value = rows[0] ?? null;
    }
  } catch {
    errorText.value = "契约加载失败，请稍后重试";
  } finally {
    loading.value = false;
  }
}

async function openForm() {
  formOpen.value = true;
  try {
    suites.value = await listTestSuites();
  } catch {
    suites.value = [];
  }
  selectedSuiteId.value = suites.value[0]?.id ?? "";
}

function buildEntityRef(): ContractCreateBody["entity"] {
  if (props.entityType === "dataProduct") {
    const ref: ContractCreateBody["entity"] = { type: "dataProduct", id: props.entity.id };
    if (props.entity.fullyQualifiedName) ref.fullyQualifiedName = props.entity.fullyQualifiedName;
    return ref;
  }
  return { type: props.entityType, fullyQualifiedName: props.fqn };
}

async function submitContract() {
  const name = formName.value.trim();
  if (!name || saving.value) return;
  saving.value = true;
  try {
    const body: ContractCreateBody = { name, entity: buildEntityRef() };
    if (formDescription.value.trim()) body.description = formDescription.value.trim();
    if (selectedSuiteId.value) body.testSuite = { id: selectedSuiteId.value, type: "testSuite" };
    if (formFreshness.value) body.sla = { freshness: Number(formFreshness.value) };
    contract.value = await createContract(body);
    formOpen.value = false;
    formName.value = "";
    formDescription.value = "";
    formFreshness.value = "";
    notifySuccess(`契约已创建: ${name}`);
    emit("refresh");
  } catch {
    await confirmAction({ title: "创建失败", description: "契约创建失败，请稍后重试" });
  } finally {
    saving.value = false;
  }
}

function schemaLabel(col: Record<string, unknown>): string {
  return typeof col.name === "string" ? col.name : JSON.stringify(col);
}

function semanticLabel(item: Record<string, unknown>): string {
  return typeof item.description === "string" ? item.description : JSON.stringify(item);
}

function expectationLabel(item: Record<string, unknown>): string {
  return typeof item.expectation === "string" ? item.expectation : JSON.stringify(item);
}

onMounted(loadContract);
</script>

<template>
  <div>
    <div
      v-if="errorText"
      class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm px-5 py-4 text-sm text-destructive"
      data-testid="contract-error"
    >
      {{ errorText }}
      <Button variant="outline" size="sm" class="ml-2" @click="loadContract">重试</Button>
    </div>

    <div
      v-else-if="contract"
      class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm"
      data-testid="contract-panel"
    >
      <div class="flex items-center justify-between border-b px-5 py-4">
        <div>
          <p class="text-sm font-medium">{{ contract.displayName ?? contract.name }}</p>
          <p class="text-xs text-muted-foreground">{{ contract.fullyQualifiedName }}</p>
        </div>
        <div class="flex items-center gap-2">
          <span
            v-if="contract.entityStatus"
            class="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary"
            data-testid="contract-status"
          >
            {{ contract.entityStatus }}
          </span>
          <span
            v-if="contract.latestResult"
            class="rounded-full px-2 py-0.5 text-xs font-medium"
            :class="contract.latestResult.status === 'Success' ? 'bg-emerald-500/10 text-emerald-600' : 'bg-red-500/10 text-red-600'"
            data-testid="contract-latest-result"
          >
            {{ contract.latestResult.status }}
          </span>
        </div>
      </div>

      <div class="space-y-4 px-5 py-4 text-sm">
        <section v-if="contract.schema?.length" data-testid="contract-schema">
          <h4 class="mb-1 text-xs font-medium text-muted-foreground">Schema 列</h4>
          <ul class="space-y-1">
            <li v-for="(col, i) in contract.schema" :key="i">
              <code class="rounded bg-muted px-1.5 py-0.5 text-xs">{{ schemaLabel(col) }}</code>
            </li>
          </ul>
        </section>

        <section v-if="contract.semantics?.length" data-testid="contract-semantics">
          <h4 class="mb-1 text-xs font-medium text-muted-foreground">语义约定</h4>
          <ul class="list-disc space-y-1 pl-5">
            <li v-for="(item, i) in contract.semantics" :key="i">{{ semanticLabel(item) }}</li>
          </ul>
        </section>

        <section v-if="contract.sla" data-testid="contract-sla">
          <h4 class="mb-1 text-xs font-medium text-muted-foreground">SLA</h4>
          <pre class="rounded bg-muted p-2 text-xs">{{ JSON.stringify(contract.sla, null, 2) }}</pre>
        </section>

        <section v-if="contract.qualityExpectations?.length" data-testid="contract-quality">
          <h4 class="mb-1 text-xs font-medium text-muted-foreground">质量期望</h4>
          <ul class="list-disc space-y-1 pl-5">
            <li v-for="(item, i) in contract.qualityExpectations" :key="i">
              <code class="text-xs">{{ expectationLabel(item) }}</code>
            </li>
          </ul>
        </section>
      </div>
    </div>

    <div
      v-else-if="!loading"
      class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm px-5 py-6 text-center"
      data-testid="contract-empty"
    >
      <p class="text-sm text-muted-foreground">该实体尚未挂接数据契约</p>
      <Button size="sm" class="mt-3" data-testid="create-contract" @click="openForm">创建契约</Button>

      <div v-if="formOpen" class="mx-auto mt-4 max-w-md space-y-3 text-left" data-testid="contract-form">
        <div>
          <label class="mb-1 block text-xs font-medium">契约名称</label>
          <Input v-model="formName" placeholder="如 orders-contract" data-testid="contract-name-input" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">描述</label>
          <Input v-model="formDescription" placeholder="可选" data-testid="contract-description-input" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">关联检查组</label>
          <Select
            v-model="selectedSuiteId"
            :options="suites.map((s) => ({ label: s.fullyQualifiedName ?? s.name, value: s.id }))"
            placeholder="可选"
            clearable
            data-testid="contract-suite-select"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">Freshness（小时）</label>
          <Input
            v-model="formFreshness"
            type="number"
            placeholder="可选，如 24"
            data-testid="contract-freshness-input"
          />
        </div>
        <Button size="sm" :disabled="saving || !formName.trim()" data-testid="submit-contract" @click="submitContract">
          提交
        </Button>
      </div>
    </div>

    <div v-else class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm px-5 py-6 text-sm text-muted-foreground">
      加载中…
    </div>
  </div>
</template>
