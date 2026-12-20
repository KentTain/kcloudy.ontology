<script lang="ts" setup>
import { Badge } from "@/components/ui/badge";
import type { DomainType } from "@/ontology/api/om";
import { domainTypeLabel } from "./domain-utils";

defineProps<{
  type?: DomainType;
}>();
</script>

<template>
  <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline" v-if="type">
    {{ domainTypeLabel(type) }}
  </Badge>
  <span class="text-muted-foreground" v-else>--</span>
</template>
