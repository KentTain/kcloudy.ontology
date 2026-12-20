<script lang="ts" setup>
import { ChevronDownIcon, FlaskConicalIcon, PackagePlusIcon, PlusIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import DataQualitySummary from "@/ontology/components/om/observability/data-quality/DataQualitySummary.vue";
import {
  DATA_QUALITY_TABS,
  type DataQualityTab,
} from "@/ontology/components/om/observability/data-quality/data-quality-utils";
import PackageSuiteFormDialog from "@/ontology/components/om/observability/data-quality/package-suite/PackageSuiteFormDialog.vue";
import TestSuitesView from "@/ontology/components/om/observability/data-quality/package-suite/TestSuitesView.vue";
import TestLibraryPanel from "@/ontology/components/om/observability/data-quality/TestLibraryPanel.vue";
import TestCaseFormDialog from "@/ontology/components/om/observability/data-quality/test-case/TestCaseFormDialog.vue";
import TestCasesView from "@/ontology/components/om/observability/data-quality/test-case/TestCasesView.vue";

const route = useRoute();
const router = useRouter();

const activeTab = ref<DataQualityTab>(isTab(route.query.tab) ? route.query.tab : "dashboard");
const testCaseDialogOpen = ref(false);
const packageSuiteDialogOpen = ref(false);

const titleAction = computed(() => {
  if (activeTab.value === "test-cases") {
    return {
      icon: FlaskConicalIcon,
      label: "添加检查项",
      onClick: () => {
        testCaseDialogOpen.value = true;
      },
    };
  }
  if (activeTab.value === "test-suites") {
    return {
      icon: PackagePlusIcon,
      label: "添加包检查组",
      onClick: () => {
        packageSuiteDialogOpen.value = true;
      },
    };
  }
  return null;
});

watch(activeTab, (tab) => {
  if (route.query.tab !== tab) {
    void router.replace({
      query: {
        tab,
        ...(tab === "test-suites" ? { subTab: route.query.subTab ?? "table-suites" } : {}),
      },
    });
  }
});

watch(
  () => route.query.tab,
  (tab) => {
    if (isTab(tab)) {
      activeTab.value = tab;
    }
  }
);

function isTab(value: unknown): value is DataQualityTab {
  return (
    value === "dashboard" ||
    value === "test-cases" ||
    value === "test-suites" ||
    value === "test-definitions"
  );
}

function switchTab(tab: DataQualityTab, query: Record<string, string> = {}) {
  activeTab.value = tab;
  void router.replace({
    query: {
      ...query,
      tab,
    },
  });
}
</script>

<template>
  <main class="flex h-full min-h-0 min-w-0 flex-col overflow-hidden bg-background">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 overflow-y-auto overflow-x-hidden p-4 md:p-5">
      <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div class="min-w-0 space-y-1">
          <!-- <p class="text-xs font-medium text-muted-foreground">Observability</p> -->
          <h1 class="truncate text-xl font-semibold tracking-normal">数据质控</h1>
          <p class="max-w-3xl text-sm text-muted-foreground">集中查看数据质量健康度、检查项状态、检查组与质量规则。</p>
        </div>

        <div class="flex shrink-0 flex-wrap items-center gap-2" v-if="activeTab !== 'test-definitions'">
          <Button type="button" v-if="titleAction" @click="titleAction.onClick">
            <component class="size-4" :is="titleAction.icon" />
            {{ titleAction.label }}
          </Button>

          <DropdownMenu v-else>
            <DropdownMenuTrigger as-child>
              <Button type="button">
                <PlusIcon class="size-4" />
                添加
                <ChevronDownIcon class="size-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem @click="testCaseDialogOpen = true">添加检查项</DropdownMenuItem>
              <DropdownMenuItem @click="packageSuiteDialogOpen = true">添加包检查组</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </header>

      <div class="grid min-w-0 shrink-0 gap-4">
        <Tabs v-model="activeTab">
          <TabsList class="w-fit max-w-full overflow-x-auto overflow-y-clip min-w-60">
            <TabsTrigger class="font-normal" v-for="tab in DATA_QUALITY_TABS" :key="tab.value" :value="tab.value">
              {{ tab.label }}
            </TabsTrigger>
          </TabsList>
        </Tabs>
      </div>

      <section class="min-w-0 flex-1">
        <DataQualitySummary v-if="activeTab === 'dashboard'" @switch-tab="switchTab" />
        <TestCasesView v-else-if="activeTab === 'test-cases'" v-model:create-open="testCaseDialogOpen" />
        <TestLibraryPanel v-else-if="activeTab === 'test-definitions'" />
        <TestSuitesView v-else v-model:create-open="packageSuiteDialogOpen" />
      </section>

      <TestCaseFormDialog v-if="activeTab === 'dashboard'" v-model:open="testCaseDialogOpen" />
      <PackageSuiteFormDialog v-if="activeTab === 'dashboard'" v-model:open="packageSuiteDialogOpen" />
    </div>
  </main>
</template>
