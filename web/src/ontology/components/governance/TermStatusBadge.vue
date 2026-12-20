<script setup lang="ts">
/**
 * 术语状态徽章（ui-badge 范式）：
 * Draft=描边草稿 / Approved=绿通过 / Deprecated=secondary 结束态 / Rejected=软红驳回
 */
import { computed } from "vue";

import { Badge } from "@/components";
import type { TermStatus } from "@/ontology/types";

const props = defineProps<{ status?: TermStatus }>();

const STATUS_TEXT: Record<TermStatus, string> = {
  Draft: "草稿",
  Approved: "已批准",
  Deprecated: "已废弃",
  Rejected: "已驳回",
};

const resolvedStatus = computed(() => props.status ?? "Draft");
</script>

<template>
  <Badge
    v-if="resolvedStatus === 'Approved'"
    variant="outline"
    class="h-6 px-2 leading-5 rounded-lg bg-emerald-600 text-white"
  >
    {{ STATUS_TEXT[resolvedStatus] }}
  </Badge>
  <Badge
    v-else-if="resolvedStatus === 'Rejected'"
    variant="destructive"
    class="h-6 px-2 leading-5 rounded-lg"
  >
    {{ STATUS_TEXT[resolvedStatus] }}
  </Badge>
  <Badge
    v-else-if="resolvedStatus === 'Deprecated'"
    variant="secondary"
    class="h-6 px-2 leading-5 rounded-lg"
  >
    {{ STATUS_TEXT[resolvedStatus] }}
  </Badge>
  <Badge v-else variant="outline" class="h-6 px-2 leading-5 rounded-lg">
    {{ STATUS_TEXT[resolvedStatus] }}
  </Badge>
</template>
