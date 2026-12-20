<script lang="ts" setup>
import { computed, ref } from "vue";

import type { Domain } from "@/ontology/api/om";
import ActivityFeedWidget from "@/ontology/components/om/my-data/ActivityFeedWidget.vue";
import DataAssetsWidget from "@/ontology/components/om/my-data/DataAssetsWidget.vue";
import FollowingAssetsWidget from "@/ontology/components/om/my-data/FollowingAssetsWidget.vue";
import KpiWidget from "@/ontology/components/om/my-data/KpiWidget.vue";
import MyDataHeader from "@/ontology/components/om/my-data/MyDataHeader.vue";
import { getDomainFqn } from "@/ontology/components/om/my-data/my-data-utils";
import OwnedDataWidget from "@/ontology/components/om/my-data/OwnedDataWidget.vue";
import TotalDataAssetsWidget from "@/ontology/components/om/my-data/TotalDataAssetsWidget.vue";

const selectedDomain = ref<Domain>();
const selectedDomainFqn = computed(() => getDomainFqn(selectedDomain.value));
</script>

<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-muted/60">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 overflow-y-auto overflow-x-hidden py-4 pr-0 pl-5 md:py-4 md:pr-0 md:pb-0 md:pl-5">
      <div class="pr-4 md:pr-5">
        <MyDataHeader v-model:domain="selectedDomain" />
      </div>

      <section class="grid min-w-0 grid-cols-1 items-start gap-4 pr-4 pb-5 md:pr-5 lg:grid-cols-3">
        <ActivityFeedWidget />
        <DataAssetsWidget :domain-fqn="selectedDomainFqn" />
        <OwnedDataWidget :domain-fqn="selectedDomainFqn" />
        <KpiWidget />
        <TotalDataAssetsWidget />
        <FollowingAssetsWidget :domain-fqn="selectedDomainFqn" />
      </section>
    </div>
  </main>
</template>
