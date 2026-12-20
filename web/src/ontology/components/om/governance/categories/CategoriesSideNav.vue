<script lang="ts" setup>
import {
  EditIcon,
  FolderTreeIcon,
  MoreHorizontalIcon,
  PlusIcon,
  PowerIcon,
  RefreshCwIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { watch } from "vue";
import { toast } from "vue-sonner";
import { SmartTooltip } from "@/components";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import type { Classification } from "@/ontology/api/om";
import CategoryStatusBadge from "./CategoryStatusBadge.vue";
import {
  categoryDisplayName,
  isSystemProvider,
  isTierClassification,
  normalizeFqn,
} from "./category-utils";

const props = defineProps<{
  classifications: Classification[];
  error?: string;
  loading?: boolean;
  selectedFqn?: string;
}>();

const emit = defineEmits<{
  add: [];
  addTag: [classification: Classification];
  delete: [classification: Classification];
  edit: [classification: Classification];
  retry: [];
  select: [fqn: string];
  toggleDisabled: [classification: Classification];
}>();

const skeletonRows = [
  { badge: false, metaWidth: "w-14", titleWidth: "w-28" },
  { badge: true, metaWidth: "w-16", titleWidth: "w-36" },
  { badge: false, metaWidth: "w-12", titleWidth: "w-24" },
  { badge: false, metaWidth: "w-20", titleWidth: "w-32" },
  { badge: true, metaWidth: "w-14", titleWidth: "w-40" },
  { badge: false, metaWidth: "w-16", titleWidth: "w-28" },
  { badge: false, metaWidth: "w-12", titleWidth: "w-32" },
  { badge: true, metaWidth: "w-20", titleWidth: "w-24" },
];

function canAddTag(classification: Classification) {
  return classification.disabled !== true;
}

function canDelete(classification: Classification) {
  return (
    Boolean(classification.id) && !isSystemProvider(classification) && !classification.disabled
  );
}

function canToggleDisabled(classification: Classification) {
  return Boolean(classification.id) && !isTierClassification(classification);
}

watch(
  () => props.error,
  (error) => {
    if (error) {
      toast.error(error);
    }
  }
);
</script>

<template>
  <aside class="flex h-full w-75 min-w-0 flex-col overflow-hidden rounded-lg bg-background shadow-xs">
    <div class="flex items-center justify-between border-b px-4 py-3">
      <div class="min-w-0">
        <h2 class="truncate text-sm font-semibold">分类</h2>
        <p class="truncate text-xs text-muted-foreground">Governance / Classification</p>
      </div>
      <div class="flex items-center gap-2">
        <Button aria-label="新增分类" size="icon-sm" title="新增分类" type="button" variant="ghost" @click="emit('add')">
          <PlusIcon class="size-4" />
        </Button>
        <Button aria-label="刷新" size="icon-sm" title="刷新" type="button" variant="ghost" @click="emit('retry')">
          <RefreshCwIcon class="size-4" />
        </Button>
      </div>
    </div>

    <div class="categories-side-nav-scroll min-h-0 flex-1 overflow-y-auto overflow-x-hidden p-3">
      <div aria-hidden="true" class="grid gap-1" v-if="loading">
        <div class="flex w-full min-w-0 max-w-full items-center gap-1 overflow-hidden rounded-md pr-1" v-for="(row, index) in skeletonRows" :key="index">
          <div class="flex min-w-0 flex-1 items-center gap-3 overflow-hidden px-2 py-2">
            <Skeleton class="size-8 shrink-0 rounded-md" />
            <div class="min-w-0 flex-1 space-y-2 overflow-hidden">
              <Skeleton :class="cn('h-4 max-w-full', row.titleWidth)" />
              <div class="flex min-w-0 items-center gap-2 overflow-hidden">
                <Skeleton class="h-4 w-8 shrink-0 rounded-full" v-if="row.badge" />
                <Skeleton :class="cn('h-3 max-w-full', row.metaWidth)" />
              </div>
            </div>
          </div>
          <Skeleton class="size-8 shrink-0 rounded-md opacity-70" />
        </div>
      </div>

      <div class="rounded-md border border-dashed p-6 text-center text-sm text-muted-foreground" v-else-if="classifications.length === 0">暂无分类</div>

      <nav class="grid min-w-0 gap-1 overflow-hidden" v-else>
        <div
          v-for="classification in classifications"
          :key="normalizeFqn(classification)"
          :class="cn(
            'group flex w-full min-w-0 max-w-full items-center gap-1 overflow-hidden rounded-md pr-1 transition hover:bg-accent hover:text-accent-foreground',
            selectedFqn === normalizeFqn(classification) ? 'bg-accent text-accent-foreground' : 'text-muted-foreground',
          )">
          <button
            class="flex min-w-0 flex-1 items-center gap-3 overflow-hidden px-2 py-2 text-left text-sm"
            type="button"
            @click="emit('select', normalizeFqn(classification))">
            <div class="flex size-8 shrink-0 items-center justify-center rounded-md bg-[#f1eeff] text-[#7258f5]">
              <FolderTreeIcon class="size-4" />
            </div>
            <span class="min-w-0 flex-1 overflow-hidden">
              <SmartTooltip
                class="block w-full min-w-0 max-w-full overflow-hidden truncate whitespace-nowrap font-medium text-foreground"
                only-ellipsis-open
                :content="categoryDisplayName(classification)">
                {{ categoryDisplayName(classification) }}
              </SmartTooltip>
              <span class="mt-1 flex min-w-0 max-w-full items-center gap-2 overflow-hidden">
                <CategoryStatusBadge disabled short v-if="classification.disabled" />
                <span class="min-w-0 truncate text-xs text-muted-foreground">{{ classification.name }}</span>
                <span class="min-w-0 truncate text-xs text-muted-foreground">{{ classification.termCount ?? 0 }} 个标签</span>
              </span>
            </span>
          </button>

          <DropdownMenu :modal="false">
            <DropdownMenuTrigger as-child>
              <Button
                class="shrink-0 opacity-0 transition-opacity group-hover:opacity-100 data-[state=open]:opacity-100"
                size="icon-sm"
                type="button"
                variant="ghost"
                :aria-label="`更多操作 ${categoryDisplayName(classification)}`"
                @click="$event.stopPropagation()">
                <MoreHorizontalIcon class="size-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" class="w-32">
              <DropdownMenuItem :disabled="!canAddTag(classification)" @click.stop="emit('addTag', classification)">
                <PlusIcon class="size-4" />
                新增标签
              </DropdownMenuItem>
              <DropdownMenuItem @click.stop="emit('edit', classification)">
                <EditIcon class="size-4" />
                编辑
              </DropdownMenuItem>
              <DropdownMenuItem :disabled="!canToggleDisabled(classification)" @click.stop="emit('toggleDisabled', classification)">
                <PowerIcon class="size-4" />
                {{ classification.disabled ? "启用分类" : "禁用分类" }}
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" :disabled="!canDelete(classification)" @click.stop="emit('delete', classification)">
                <Trash2Icon class="size-4" />
                删除
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </nav>
    </div>
  </aside>
</template>

<style scoped>
.categories-side-nav-scroll {
  scrollbar-width: none;
}

.categories-side-nav-scroll::-webkit-scrollbar {
  width: 0;
  height: 0;
}

.categories-side-nav-scroll:hover {
  scrollbar-color: #ccc transparent;
  scrollbar-width: thin;
}

.categories-side-nav-scroll:hover::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

.categories-side-nav-scroll:hover::-webkit-scrollbar-track {
  background: transparent;
}
</style>
