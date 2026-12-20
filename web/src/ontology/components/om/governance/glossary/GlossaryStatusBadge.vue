<script lang="ts" setup>
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { EntityStatus } from "@/ontology/api/om";
import { statusLabel } from "./glossary-utils";

const props = defineProps<{
  class?: string;
  deleted?: boolean;
  disabled?: boolean;
  short?: boolean;
  status?: EntityStatus;
}>();
</script>

<template>
  <Badge variant="secondary" v-if="deleted" :class="cn('h-6 px-2 leading-5 rounded-lg', props.class)"> 已删除 </Badge>
  <Badge variant="secondary" v-else-if="disabled" :class="cn('h-6 px-2 leading-5 rounded-lg', props.class)">
    {{ short ? "禁用" : "已禁用" }}
  </Badge>
  <Badge v-else-if="(status || 'Approved') === 'Approved'" :class="cn('h-6 px-2 leading-5 rounded-lg', props.class)">
    {{ statusLabel(status) }}
  </Badge>
  <Badge variant="destructive" v-else-if="status === 'Rejected'" :class="cn('h-6 px-2 leading-5 rounded-lg', props.class)">
    {{ statusLabel(status) }}
  </Badge>
  <Badge
    variant="outline"
    v-else-if="status === 'InReview'"
    :class="cn('h-6 px-2 leading-5 rounded-lg border-transparent bg-blue-600 text-white', props.class)">
    {{ statusLabel(status) }}
  </Badge>
  <Badge variant="secondary" v-else-if="status === 'Deprecated' || status === 'Archived'" :class="cn('h-6 px-2 leading-5 rounded-lg', props.class)">
    {{ statusLabel(status) }}
  </Badge>
  <Badge variant="outline" v-else :class="cn('h-6 px-2 leading-5 rounded-lg', props.class)">
    {{ statusLabel(status) }}
  </Badge>
</template>
