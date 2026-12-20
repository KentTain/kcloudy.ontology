<script lang="ts" setup>
import { computed } from "vue";

import { Badge } from "@/components/ui/badge";
import type { OntologyEdge, OntologyGraphData, OntologyNode } from "./types";

const props = defineProps<{
  graphData: OntologyGraphData | null;
  node: OntologyNode;
}>();

const nodeById = computed(
  () => new Map((props.graphData?.nodes ?? []).map((node) => [node.id, node]))
);

const outgoing = computed(() =>
  (props.graphData?.edges ?? []).filter(
    (edge) => edge.from === props.node.id && edge.relationType !== "hasGlossaryTerm"
  )
);
const incoming = computed(() =>
  (props.graphData?.edges ?? []).filter(
    (edge) => edge.to === props.node.id && edge.relationType !== "hasGlossaryTerm"
  )
);

function relationTarget(edge: OntologyEdge, direction: "incoming" | "outgoing") {
  return nodeById.value.get(direction === "incoming" ? edge.from : edge.to);
}
</script>

<template>
  <div class="space-y-4">
    <section>
      <h3 class="text-sm font-medium">传出关系</h3>
      <div class="mt-2 space-y-1" v-if="outgoing.length">
        <div class="rounded-md p-3 py-2 bg-muted" v-for="edge in outgoing" :key="`${edge.from}-${edge.to}-${edge.relationType}`">
          <div class="flex items-center gap-2">
            <Badge class="h-6 px-2 leading-5 rounded-lg font-medium" variant="secondary">{{ edge.relationType }} ：</Badge>
            <span class="min-w-0 truncate text-sm">{{ relationTarget(edge, "outgoing")?.label ?? edge.to }}</span>
          </div>
        </div>
      </div>
      <p class="mt-2 text-sm text-muted-foreground" v-else>暂无出向关系</p>
    </section>
    <section>
      <h3 class="text-sm font-medium">传入关系</h3>
      <div class="mt-2 space-y-2" v-if="incoming.length">
        <div class="rounded-md p-3 py-2 bg-muted" v-for="edge in incoming" :key="`${edge.from}-${edge.to}-${edge.relationType}`">
          <div class="flex items-center gap-2">
            <Badge class="h-6 px-2 leading-5 rounded-lg font-medium" variant="secondary">{{ edge.relationType }} ：</Badge>
            <span class="min-w-0 truncate text-sm">{{ relationTarget(edge, "incoming")?.label ?? edge.from }}</span>
          </div>
        </div>
      </div>
      <p class="mt-2 text-sm text-muted-foreground" v-else>暂无入向关系</p>
    </section>
  </div>
</template>
