<script setup lang="ts">
/**
 * 版本时间线（C2 4.3）：倒序版本号 + 快照时间 + 一键进 diff。
 * 单版本（含零版本）时禁用对比入口，提示无对比对象。
 */
import { computed } from "vue";
import { RouterLink } from "vue-router";

import { Button } from "@/components";

interface VersionRow {
  version: number;
  updatedAt?: string | number;
  [key: string]: unknown;
}

const props = defineProps<{
  versions: VersionRow[];
  entityType: string;
  fqn: string;
}>();

const rows = computed(() => [...props.versions].sort((a, b) => b.version - a.version));

/** 单版本对比禁用：无第二个版本可作对比基线 */
const diffDisabled = computed(() => rows.value.length <= 1);

function formatTime(value: string | number | undefined): string {
  if (value === undefined || value === null) return "-";
  return new Date(value).toLocaleString();
}

function versionDiffRoute(version: number): string {
  return `/ontology/entities/${props.entityType}/${encodeURIComponent(props.fqn)}/versions/${version}`;
}
</script>

<template>
  <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm">
    <div class="flex items-center justify-between border-b px-5 py-3 text-sm font-medium">
      <span>版本历史</span>
      <span v-if="diffDisabled" class="text-xs font-normal text-muted-foreground">
        仅一个版本，暂无对比对象
      </span>
    </div>
    <div class="px-5 py-4" data-testid="entity-versions">
      <p v-if="!rows.length" class="text-sm text-muted-foreground" data-testid="versions-empty">
        暂无版本快照
      </p>
      <ol v-else class="relative space-y-3 border-l pl-5" data-testid="versions-timeline">
        <li
          v-for="row in rows"
          :key="row.version"
          class="relative flex items-center justify-between gap-3 text-sm"
          :data-testid="`version-row-${row.version}`"
        >
          <span class="absolute -left-[1.42rem] top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full bg-primary/60" />
          <span>
            <span class="font-medium">v{{ row.version }}</span>
            <span class="ml-2 text-xs text-muted-foreground">{{ formatTime(row.updatedAt) }}</span>
          </span>
          <RouterLink v-if="!diffDisabled" :to="versionDiffRoute(row.version)">
            <Button variant="ghost" size="sm" :data-testid="`version-diff-${row.version}`">
              查看差异
            </Button>
          </RouterLink>
          <Button
            v-else
            variant="ghost"
            size="sm"
            disabled
            :data-testid="`version-diff-${row.version}`"
          >
            查看差异
          </Button>
        </li>
      </ol>
    </div>
  </div>
</template>
