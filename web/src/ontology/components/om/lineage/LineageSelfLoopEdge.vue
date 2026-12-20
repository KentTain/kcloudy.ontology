<script lang="ts" setup>
import { BaseEdge, type EdgeProps } from "@vue-flow/core";
import { computed } from "vue";

const props = defineProps<EdgeProps>();

const edgePath = computed(() => {
  const sourceX = props.sourceX;
  const sourceY = props.sourceY;
  const targetX = props.targetX;
  const targetY = props.targetY;
  const centerX = (sourceX + targetX) / 2;
  const loopHeight = Math.max(Math.abs(sourceY - targetY) + 90, 110);
  const topY = Math.min(sourceY, targetY) - loopHeight;
  const controlOffset = Math.max(Math.abs(sourceX - targetX) * 0.35, 110);

  return [
    `M ${sourceX} ${sourceY}`,
    `C ${sourceX + controlOffset} ${sourceY}`,
    `${sourceX + controlOffset} ${topY}`,
    `${centerX} ${topY}`,
    `C ${targetX - controlOffset} ${topY}`,
    `${targetX - controlOffset} ${targetY}`,
    `${targetX} ${targetY}`,
  ].join(" ");
});
</script>

<template>
  <BaseEdge :id="id" :interaction-width="interactionWidth ?? 20" :marker-end="markerEnd" :marker-start="markerStart" :path="edgePath" :style="style" />
</template>
