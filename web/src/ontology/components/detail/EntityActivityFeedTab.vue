<script setup lang="ts">
/**
 * 动态 tab（全类型，C10-B1 5.5 双区升级 + C10 余项 B1 尾巴）：
 * 上区实体会话评论区（输入建线程 + 线程卡片展开回帖/删帖，GET /feed 按 about 过滤；
 * reactions 表情栏 8 型 toggle + @提及渲染高亮与插入辅助）
 * + 下区变更事件轮询（GET /events，entityType 过滤，after 游标向后翻页，与 SSE 同源）。
 * 两区空态独立；线程/帖子仅创建人可删（后端 403 前端 toast）。
 */

import { onMounted, ref } from "vue";

import { Button, Loading } from "@/components";
import { useUserStore } from "@/framework/stores";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  addThreadPost,
  createThread,
  deleteThread,
  deleteThreadPost,
  type FeedPost,
  type FeedThread,
  listThreadPosts,
  listThreads,
  togglePostReaction,
  toggleThreadReaction,
} from "@/ontology/api/collaboration/feed";
import { buildEntityLink } from "@/ontology/api/collaboration/tasks";
import { type ChangeEvent, listChangeEvents } from "@/ontology/api/shared/entityDataPlane";
import type { OmEntityDetail } from "@/ontology/api/shared/entityEngine";
import MentionInsert from "@/ontology/components/collaboration/MentionInsert.vue";
import MentionText from "@/ontology/components/collaboration/MentionText.vue";
import ReactionBar from "@/ontology/components/collaboration/ReactionBar.vue";

const props = defineProps<{
  collection: string;
  entityType: string;
  entity: OmEntityDetail;
}>();

const userStore = useUserStore();
const currentUserId = () => userStore.userInfo?.id ?? "";

// ========== 上区：会话评论区（C10-B1） ==========

const THREAD_PAGE_SIZE = 20;

const threadsLoading = ref(false);
const threads = ref<FeedThread[]>([]);
const threadCount = ref(0);
const threadOffset = ref(0);
const newThreadMessage = ref("");
const threadBusy = ref(false);

/** 展开态：threadId → posts（懒加载） */
const expandedPosts = ref<Record<string, FeedPost[]>>({});
const expandedLoading = ref<Record<string, boolean>>({});
const replyDrafts = ref<Record<string, string>>({});

const entityFqn = () => String(props.entity?.fullyQualifiedName ?? "");

async function loadThreads(reset = true) {
  threadBusy.value = true;
  if (reset) {
    threadsLoading.value = true;
    threadOffset.value = 0;
  }
  try {
    const batch = await listThreads({
      about: buildEntityLink(props.entityType, entityFqn()),
      limit: THREAD_PAGE_SIZE,
      offset: threadOffset.value,
    });
    threads.value = reset ? batch : [...threads.value, ...batch];
    // count 单独取（裸体 int），不足一页时以累计数兜底展示
    if (batch.length === THREAD_PAGE_SIZE) {
      threadOffset.value += THREAD_PAGE_SIZE;
    }
    threadCount.value = threads.value.length;
  } catch (error) {
    notifyError(getErrorMessage(error, "会话加载失败"));
  } finally {
    threadsLoading.value = false;
    threadBusy.value = false;
  }
}

async function handleCreateThread() {
  const message = newThreadMessage.value.trim();
  if (!message || threadBusy.value) return;
  threadBusy.value = true;
  try {
    await createThread({
      about: buildEntityLink(props.entityType, entityFqn()),
      message,
    });
    newThreadMessage.value = "";
    notifySuccess("会话已发起");
    await loadThreads(true);
  } catch (error) {
    notifyError(getErrorMessage(error, "发起会话失败"));
  } finally {
    threadBusy.value = false;
  }
}

async function toggleThread(thread: FeedThread) {
  if (expandedPosts.value[thread.id]) {
    delete expandedPosts.value[thread.id];
    return;
  }
  expandedLoading.value[thread.id] = true;
  try {
    expandedPosts.value[thread.id] = await listThreadPosts(thread.id);
  } catch (error) {
    notifyError(getErrorMessage(error, "帖子加载失败"));
  } finally {
    expandedLoading.value[thread.id] = false;
  }
}

async function handleReply(thread: FeedThread) {
  const message = (replyDrafts.value[thread.id] ?? "").trim();
  if (!message || threadBusy.value) return;
  threadBusy.value = true;
  try {
    await addThreadPost(thread.id, message);
    replyDrafts.value[thread.id] = "";
    expandedPosts.value[thread.id] = await listThreadPosts(thread.id);
    thread.postsCount = (thread.postsCount ?? 0) + 1;
  } catch (error) {
    notifyError(getErrorMessage(error, "回帖失败"));
  } finally {
    threadBusy.value = false;
  }
}

async function handleDeleteThread(thread: FeedThread) {
  if (threadBusy.value) return;
  threadBusy.value = true;
  try {
    await deleteThread(thread.id);
    notifySuccess("会话已删除");
    await loadThreads(true);
  } catch (error) {
    notifyError(getErrorMessage(error, "删除会话失败（仅创建人可删）"));
  } finally {
    threadBusy.value = false;
  }
}

async function handleDeletePost(thread: FeedThread, post: FeedPost) {
  if (threadBusy.value) return;
  threadBusy.value = true;
  try {
    await deleteThreadPost(post.id);
    expandedPosts.value[thread.id] = await listThreadPosts(thread.id);
    thread.postsCount = Math.max((thread.postsCount ?? 0) - 1, 0);
  } catch (error) {
    notifyError(getErrorMessage(error, "删帖失败（仅创建人可删）"));
  } finally {
    threadBusy.value = false;
  }
}

// ========== reactions 切换 + @提及（C10 余项 B1 尾巴） ==========

async function handleToggleThreadReaction(thread: FeedThread, reactionType: string) {
  if (threadBusy.value) return;
  threadBusy.value = true;
  try {
    const updated = await toggleThreadReaction(thread.id, reactionType);
    thread.reactions = updated.reactions ?? [];
  } catch (error) {
    notifyError(getErrorMessage(error, "表情操作失败"));
  } finally {
    threadBusy.value = false;
  }
}

async function handleTogglePostReaction(thread: FeedThread, post: FeedPost, reactionType: string) {
  if (threadBusy.value) return;
  threadBusy.value = true;
  try {
    const updated = await togglePostReaction(thread.id, post.id, reactionType);
    const posts = expandedPosts.value[thread.id] ?? [];
    const index = posts.findIndex((item) => item.id === post.id);
    if (index >= 0) {
      posts.splice(index, 1, { ...post, reactions: updated.reactions ?? [] });
    }
  } catch (error) {
    notifyError(getErrorMessage(error, "表情操作失败"));
  } finally {
    threadBusy.value = false;
  }
}

/** @提及插入：把 `@name` 追加进新线程草稿（带前置空格防粘连） */
function appendThreadMention(mention: string) {
  const separator = newThreadMessage.value && !newThreadMessage.value.endsWith(" ") ? " " : "";
  newThreadMessage.value = `${newThreadMessage.value}${separator}${mention} `;
}

/** @提及插入：把 `@name` 追加进对应线程的回帖草稿 */
function appendReplyMention(threadId: string, mention: string) {
  const current = replyDrafts.value[threadId] ?? "";
  const separator = current && !current.endsWith(" ") ? " " : "";
  replyDrafts.value[threadId] = `${current}${separator}${mention} `;
}

// ========== 下区：变更事件（原有逻辑保留） ==========

const loading = ref(false);
const loadingMore = ref(false);
const events = ref<ChangeEvent[]>([]);
const cursor = ref<string | null>(null);
const exhausted = ref(false);

const PAGE_SIZE = 30;

async function loadEvents(reset = true) {
  const appending = !reset;
  if (appending) {
    loadingMore.value = true;
  } else {
    loading.value = true;
    events.value = [];
    cursor.value = null;
    exhausted.value = false;
  }
  try {
    const batch = await listChangeEvents({
      limit: PAGE_SIZE,
      after: appending ? (cursor.value ?? undefined) : undefined,
      entityType: props.entityType,
    });
    if (appending) {
      events.value = [...events.value, ...batch];
    } else {
      events.value = batch;
    }
    if (batch.length < PAGE_SIZE) {
      exhausted.value = true;
    } else {
      cursor.value = String(batch[batch.length - 1]?.id ?? "");
    }
  } catch (error) {
    notifyError(getErrorMessage(error, "动态加载失败"));
  } finally {
    loading.value = false;
    loadingMore.value = false;
  }
}

onMounted(() => {
  loadEvents(true);
  void loadThreads(true);
});
</script>

<template>
  <div class="space-y-4" data-testid="activity-feed-tab">
    <!-- 上区：会话评论区（C10-B1） -->
    <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="threads-section">
      <div class="flex items-center justify-between border-b px-5 py-3">
        <span class="text-sm font-medium">会话（{{ threadCount }}）</span>
        <Button variant="ghost" size="sm" :disabled="threadsLoading" @click="loadThreads(true)">
          刷新
        </Button>
      </div>
      <div class="flex items-center gap-2 px-5 py-3">
        <textarea
          v-model="newThreadMessage"
          class="min-h-10 flex-1 rounded-md border bg-transparent px-3 py-2 text-sm"
          placeholder="发起会话（Markdown，@用户名 提及）"
          data-testid="new-thread-input"
          @keyup.ctrl.enter="handleCreateThread"
        />
        <MentionInsert test-id="thread-mention-insert" @insert="appendThreadMention" />
        <Button
          size="sm"
          :disabled="threadBusy || !newThreadMessage.trim()"
          data-testid="create-thread-button"
          @click="handleCreateThread"
        >
          发起会话
        </Button>
      </div>
      <div v-if="threadsLoading" class="px-5 py-4"><Loading /></div>
      <ul v-else-if="threads.length" class="divide-y px-5 py-2" data-testid="thread-list">
        <li v-for="thread in threads" :key="thread.id" class="py-3" :data-testid="`thread-${thread.id}`">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <div class="break-words text-sm"><MentionText :text="thread.message" /></div>
              <div class="mt-1 text-xs text-muted-foreground">
                {{ thread.createdBy }} · {{ thread.createdAt ?? "-" }}
              </div>
            </div>
            <div class="flex shrink-0 items-center gap-1">
              <Button
                variant="ghost"
                size="sm"
                :data-testid="`toggle-thread-${thread.id}`"
                @click="toggleThread(thread)"
              >
                回帖（{{ thread.postsCount }}）
              </Button>
              <Button
                v-if="thread.createdBy === currentUserId()"
                variant="ghost"
                size="sm"
                class="text-destructive"
                :data-testid="`delete-thread-${thread.id}`"
                @click="handleDeleteThread(thread)"
              >
                删除
              </Button>
            </div>
          </div>
          <!-- 线程级 reactions（C10 余项 B1 尾巴） -->
          <div class="mt-1.5">
            <ReactionBar
              :reactions="thread.reactions ?? []"
              :current-user-id="currentUserId()"
              :busy="threadBusy"
              @toggle="(type) => handleToggleThreadReaction(thread, type)"
            />
          </div>
          <!-- 帖子展开区 -->
          <div
            v-if="expandedPosts[thread.id] || expandedLoading[thread.id]"
            class="mt-2 space-y-2 rounded-md bg-muted/40 p-3"
            :data-testid="`thread-posts-${thread.id}`"
          >
            <div v-if="expandedLoading[thread.id]" class="text-xs text-muted-foreground">加载中…</div>
            <template v-else>
              <div
                v-for="post in expandedPosts[thread.id]"
                :key="post.id"
                class="flex items-start justify-between gap-2"
                :data-testid="`post-${post.id}`"
              >
                <div class="min-w-0">
                  <div class="break-words text-sm"><MentionText :text="post.message" /></div>
                  <div class="text-xs text-muted-foreground">{{ post.createdBy }} · {{ post.createdAt ?? "-" }}</div>
                  <!-- 帖子级 reactions -->
                  <div class="mt-1">
                    <ReactionBar
                      :reactions="post.reactions ?? []"
                      :current-user-id="currentUserId()"
                      :busy="threadBusy"
                      @toggle="(type) => handleTogglePostReaction(thread, post, type)"
                    />
                  </div>
                </div>
                <Button
                  v-if="post.createdBy === currentUserId()"
                  variant="ghost"
                  size="sm"
                  class="h-6 px-2 text-xs text-destructive"
                  :data-testid="`delete-post-${post.id}`"
                  @click="handleDeletePost(thread, post)"
                >
                  删除
                </Button>
              </div>
              <div v-if="!expandedPosts[thread.id]?.length" class="text-xs text-muted-foreground">
                暂无回帖
              </div>
              <div class="flex items-center gap-2">
                <input
                  v-model="replyDrafts[thread.id]"
                  class="h-8 flex-1 rounded-md border bg-transparent px-2 text-sm"
                  placeholder="回帖（@用户名 提及）"
                  :data-testid="`reply-input-${thread.id}`"
                  @keyup.enter="handleReply(thread)"
                />
                <MentionInsert
                  :test-id="`reply-mention-insert-${thread.id}`"
                  @insert="(mention) => appendReplyMention(thread.id, mention)"
                />
                <Button
                  size="sm"
                  :disabled="threadBusy || !(replyDrafts[thread.id] ?? '').trim()"
                  :data-testid="`reply-button-${thread.id}`"
                  @click="handleReply(thread)"
                >
                  回帖
                </Button>
              </div>
            </template>
          </div>
        </li>
      </ul>
      <div v-else class="px-5 py-4 text-sm text-muted-foreground" data-testid="threads-empty">
        暂无会话，发起第一条讨论
      </div>
    </div>

    <!-- 下区：变更事件（原有） -->
    <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
      <div class="flex items-center justify-between border-b px-5 py-3">
        <span class="text-sm font-medium">变更动态（{{ entityType }}）</span>
        <Button variant="ghost" size="sm" @click="loadEvents(true)">刷新</Button>
      </div>
      <div v-if="loading" class="px-5 py-4"><Loading /></div>
      <ul v-else-if="events.length" class="divide-y px-5 py-2" data-testid="activity-feed-list">
        <li v-for="event in events" :key="String(event.id)" class="flex items-center justify-between py-2.5 text-sm">
          <div class="flex items-center gap-2">
            <span class="rounded-md bg-muted/50 px-2 py-0.5 text-xs font-medium">{{ event.eventType ?? "event" }}</span>
            <span class="text-muted-foreground">{{ event.entityId ?? event.entityFullyQualifiedName ?? "-" }}</span>
          </div>
          <span class="text-xs text-muted-foreground">{{ String(event.id) }}</span>
        </li>
      </ul>
      <div v-else class="px-5 py-4 text-sm text-muted-foreground" data-testid="activity-feed-empty">
        暂无变更动态
      </div>
      <div v-if="!loading && events.length && !exhausted" class="border-t px-5 py-3 text-center">
        <Button variant="ghost" size="sm" :disabled="loadingMore" data-testid="load-more-events" @click="loadEvents(false)">
          {{ loadingMore ? "加载中…" : "加载更多" }}
        </Button>
      </div>
    </div>
  </div>
</template>
