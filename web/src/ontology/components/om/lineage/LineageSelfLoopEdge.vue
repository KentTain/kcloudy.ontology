<script lang="ts" setup>
import { BaseEdge } from "@vue-flow/core";
import { computed, type CSSProperties } from "vue";

// 本地声明替代跨包 EdgeProps 类型：compiler-sfc 静态解析自子仓物理路径无法
// 上溯主仓 node_modules，defineProps 类型须自持（本地 build 首次暴露的预存问题）
interface SelfLoopEdgeProps {
  id?: string;
  interactionWidth?: number;
  markerEnd?: string;
  markerStart?: string;
  path?: string;
  sourceX: number;
  sourceY: number;
  style?: CSSProperties;
  targetX: number;
  targetY: number;
}

const props = defineProps<SelfLoopEdgeProps>();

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
