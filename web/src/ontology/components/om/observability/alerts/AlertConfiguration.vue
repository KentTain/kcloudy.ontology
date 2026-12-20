<script lang="ts" setup>
import { Badge } from "@/components/ui/badge";
import type { AlertDestination, AlertRuleInput, EventSubscription } from "@/ontology/api/om";
import {
  alertDisplayName,
  destinationTypeLabel,
  effectLabel,
  receiversToString,
} from "./alert-options";

defineProps<{
  alert: EventSubscription;
}>();

function ruleArguments(rule: AlertRuleInput) {
  return (rule.arguments ?? [])
    .map((argument) => `${argument.name}: ${argument.input?.join(", ") || "--"}`)
    .join("；");
}

function destinationSummary(destination: AlertDestination) {
  const type =
    destination.category === "External"
      ? destination.type
      : destination.destinationType || destination.category;
  const config = destination.config ?? {};

  if (destination.type === "Email" || type === "Email") {
    return receiversToString(config.receivers) || "--";
  }
  if (config.endpoint) {
    return config.endpoint;
  }
  if (config.sendToAdmins) {
    return "发送给管理员";
  }
  if (config.sendToOwners) {
    return "发送给所有者";
  }
  if (config.sendToFollowers) {
    return "发送给关注者";
  }
  return "--";
}
</script>

<template>
  <div class="grid gap-4 rounded-md border p-4">
    <section class="grid gap-3 ">
      <div>
        <h3 class="text-sm font-medium">来源</h3>
        <p class="text-xs text-muted-foreground mt-1">通知 {{ alertDisplayName(alert) }} 监听的资源类型。</p>
      </div>
      <div class="flex flex-wrap gap-2">
        <Badge class="h-6 px-2 leading-5 rounded-lg" variant="secondary" v-for="resource in alert.filteringRules?.resources ?? []" :key="resource">
          {{ resource }}
        </Badge>
        <span class="text-sm text-muted-foreground" v-if="!alert.filteringRules?.resources?.length">--</span>
      </div>
    </section>

    <section class="grid gap-3">
      <div>
        <h3 class="text-sm font-medium">过滤器</h3>
        <p class="text-xs text-muted-foreground mt-1">事件进入触发器前应用的过滤规则。</p>
      </div>
      <div class="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground" v-if="!alert.input?.filters?.length">暂无过滤器</div>
      <div class="grid gap-2 rounded-md border p-3" v-for="(filter, index) in alert.input?.filters ?? []" :key="`filter-${index}`">
        <div class="flex items-center justify-between gap-2">
          <span class="font-medium">{{ filter.name || "--" }}</span>
          <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline">{{ effectLabel(filter.effect) }}</Badge>
        </div>
        <p class="text-sm text-muted-foreground" v-if="ruleArguments(filter)">{{ ruleArguments(filter) }}</p>
      </div>
    </section>

    <section class="grid gap-3">
      <div>
        <h3 class="text-sm font-medium">触发器</h3>
        <p class="text-xs text-muted-foreground mt-1">匹配后触发通知的动作规则。</p>
      </div>
      <div class="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground" v-if="!alert.input?.actions?.length">暂无触发器</div>
      <div class="grid gap-2 rounded-md border p-3" v-for="(action, index) in alert.input?.actions ?? []" :key="`action-${index}`">
        <div class="flex items-center justify-between gap-2">
          <span class="font-medium">{{ action.name || "--" }}</span>
          <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline">{{ effectLabel(action.effect) }}</Badge>
        </div>
        <p class="text-sm text-muted-foreground" v-if="ruleArguments(action)">{{ ruleArguments(action) }}</p>
      </div>
    </section>

    <section class="grid gap-3">
      <div>
        <h3 class="text-sm font-medium">目的地</h3>
        <p class="text-xs text-muted-foreground mt-1">通知事件会被发送到以下内部或外部通道。</p>
      </div>
      <div class="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground" v-if="!alert.destinations?.length">暂无目的地</div>
      <div class="grid gap-2 rounded-md border p-3" v-for="(destination, index) in alert.destinations ?? []" :key="destination.id ?? index">
        <div class="flex flex-wrap items-center gap-2">
          <Badge class="h-6 px-2 leading-5 rounded-lg" variant="secondary"
            >{{ destinationTypeLabel(destination.category === "External" ? destination.type : destination.category) }}</Badge
          >
          <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline" v-if="destination.type && destination.category !== 'External'"
            >{{ destinationTypeLabel(destination.type) }}</Badge
          >
          <span class="text-sm text-muted-foreground">超时 {{ destination.timeout ?? "--" }}s / 读取 {{ destination.readTimeout ?? "--" }}s</span>
        </div>
        <p class="break-all text-sm">{{ destinationSummary(destination) }}</p>
        <p class="text-xs text-muted-foreground mt-1" v-if="destination.notifyDownstream">通知下游资产，深度 {{ destination.downstreamDepth ?? "--" }}</p>
      </div>
    </section>
  </div>
</template>
