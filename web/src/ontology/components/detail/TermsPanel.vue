<script setup lang="ts">
/**
 * 资产术语面板（C14 D1：术语建议闭环，design §前端新增）
 *
 * - 已绑术语区：实体 payload.tags 中术语通道条目（tagFQN 首段命中术语表
 *   名——glossary 与分类体系命名空间不相交），解绑走 PUT upsert 整体重写；
 * - 推荐候选区：rdf termSuggestions（服务端已排除已绑 FQN），接受 =
 *   upsert 写 {tagFQN, labelType: Manual, state: Confirmed}（与文档
 *   第三章阶段 4 绑定通道一致）；忽略 = 会话级隐藏不落库；
 * - 无写权限只读（不渲染接受/解绑按钮）；接口失败或 vectorReady=false
 *   降级「暂无推荐」。
 */
import { X } from "@lucide/vue";
import { computed, onMounted, ref } from "vue";
import { Badge } from "@/components";
import { type TermSuggestion, termSuggestions } from "@/ontology/api/catalog/rdf-search";
import { listGlossaries } from "@/ontology/api/governance/glossary";
import { type OmEntityDetail, upsertEntity } from "@/ontology/api/shared/entityEngine";

const props = defineProps<{
  entityType: string;
  entityId: string;
  collection: string;
  entity: OmEntityDetail;
  canEdit: boolean;
}>();

const emit = defineEmits<{ refreshed: [] }>();

const glossaryNames = ref<Set<string>>(new Set());
const suggestions = ref<TermSuggestion[]>([]);
const vectorReady = ref(true);
const loadFailed = ref(false);
const busy = ref(false);
/** 忽略为会话级（不落库，刷新后重新出现） */
const ignoredFqns = ref<Set<string>>(new Set());

/** 已绑术语：tags 中 tagFQN 首段命中术语表名的条目 */
const boundTags = computed(() =>
  (props.entity.tags ?? []).filter((tag) => glossaryNames.value.has(tag.tagFQN.split(".")[0] ?? ""))
);

const visibleSuggestions = computed(() =>
  suggestions.value.filter((item) => !ignoredFqns.value.has(item.fullyQualifiedName))
);

async function load() {
  loadFailed.value = false;
  try {
    const [glossaries, suggestionResult] = await Promise.all([
      listGlossaries(),
      termSuggestions(props.entityType, props.entityId),
    ]);
    glossaryNames.value = new Set(glossaries.map((item) => item.name));
    suggestions.value = suggestionResult.data;
    vectorReady.value = suggestionResult.vectorReady ?? true;
  } catch {
    suggestions.value = [];
    loadFailed.value = true;
  }
}

onMounted(load);

/** 只读键剥离：upsert body = payload 平铺 + name/FQN，tags 整体重写 */
const READ_ONLY_KEYS = new Set([
  "id",
  "version",
  "changeDescription",
  "deleted",
  "href",
  "updatedAt",
  "updatedBy",
  "createdAt",
  "createdBy",
]);

async function writeTags(tags: { tagFQN: string; labelType?: string; state?: string }[]) {
  const body: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(props.entity)) {
    if (!READ_ONLY_KEYS.has(key)) body[key] = value;
  }
  body.tags = tags;
  await upsertEntity(props.collection, body);
}

async function accept(item: TermSuggestion) {
  busy.value = true;
  try {
    const tags = [
      ...(props.entity.tags ?? []),
      { tagFQN: item.fullyQualifiedName, labelType: "Manual", state: "Confirmed" },
    ];
    await writeTags(tags);
    emit("refreshed");
  } finally {
    busy.value = false;
  }
}

async function unbind(tagFqn: string) {
  busy.value = true;
  try {
    const tags = (props.entity.tags ?? []).filter((tag) => tag.tagFQN !== tagFqn);
    await writeTags(tags);
    emit("refreshed");
  } finally {
    busy.value = false;
  }
}

function ignore(item: TermSuggestion) {
  ignoredFqns.value = new Set([...ignoredFqns.value, item.fullyQualifiedName]);
}
</script>

<template>
  <div class="space-y-4">
    <!-- 已绑术语 -->
    <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
      <div class="border-b px-5 py-3 text-sm font-medium">已绑术语</div>
      <div class="flex flex-wrap gap-2 px-5 py-4" data-testid="terms-bound">
        <Badge
          v-for="tag in boundTags"
          :key="tag.tagFQN"
          variant="outline"
          class="gap-1"
        >
          {{ tag.tagFQN }}
          <button
            v-if="canEdit && !busy"
            type="button"
            class="text-muted-foreground hover:text-foreground"
            :aria-label="`解绑 ${tag.tagFQN}`"
            :data-testid="`terms-unbind-${tag.tagFQN}`"
            @click="unbind(tag.tagFQN)"
          >
            <X class="size-3" />
          </button>
        </Badge>
        <span v-if="!boundTags.length" class="text-sm text-muted-foreground">
          暂无绑定术语
        </span>
      </div>
    </div>

    <!-- 推荐候选 -->
    <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
      <div class="border-b px-5 py-3 text-sm font-medium">推荐术语</div>
      <div class="space-y-3 px-5 py-4" data-testid="terms-suggestions">
        <div
          v-for="item in visibleSuggestions"
          :key="item.id"
          class="flex items-start justify-between gap-3 rounded-lg px-3 py-2 ring-1 ring-foreground/5"
          :data-testid="`terms-suggestion-${item.fullyQualifiedName}`"
        >
          <div class="min-w-0">
            <div class="flex items-center gap-2 text-sm font-medium">
              {{ item.displayName || item.name }}
              <span class="text-xs text-muted-foreground">{{ item.fullyQualifiedName }}</span>
            </div>
            <p v-if="item.description" class="mt-1 line-clamp-2 text-xs text-muted-foreground">
              {{ item.description }}
            </p>
            <div class="mt-1 flex flex-wrap gap-1">
              <Badge
                v-for="reason in item.reasons"
                :key="reason"
                variant="secondary"
                class="text-xs"
              >
                {{ reason }}
              </Badge>
              <span class="text-xs text-muted-foreground">
                相似度 {{ item.score.toFixed(2) }}
              </span>
            </div>
          </div>
          <div v-if="canEdit" class="flex shrink-0 gap-2">
            <button
              type="button"
              class="text-sm text-primary hover:underline disabled:opacity-50"
              :disabled="busy"
              :data-testid="`terms-accept-${item.fullyQualifiedName}`"
              @click="accept(item)"
            >
              接受
            </button>
            <button
              type="button"
              class="text-sm text-muted-foreground hover:underline"
              :data-testid="`terms-ignore-${item.fullyQualifiedName}`"
              @click="ignore(item)"
            >
              忽略
            </button>
          </div>
        </div>

        <p
          v-if="loadFailed"
          class="text-sm text-muted-foreground"
          data-testid="terms-degraded"
        >
          推荐加载失败，可稍后重试
        </p>
        <p
          v-else-if="!vectorReady"
          class="text-sm text-muted-foreground"
          data-testid="terms-degraded"
        >
          暂无推荐（向量未就绪）
        </p>
        <p
          v-else-if="!visibleSuggestions.length"
          class="text-sm text-muted-foreground"
          data-testid="terms-empty"
        >
          暂无推荐
        </p>
      </div>
    </div>
  </div>
</template>
