<script lang="ts" setup>
import { MenuIcon, PlusIcon } from "lucide-vue-next";
import { computed } from "vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Classification } from "@/ontology/api/om";
import CategoryStatusBadge from "./CategoryStatusBadge.vue";
import { categoryDisplayName, isSystemProvider } from "./category-utils";

const props = defineProps<{
  classification?: Classification;
}>();

const emit = defineEmits<{
  addTag: [];
  delete: [];
  edit: [];
  toggleDisabled: [];
  toggleSidebar: [];
}>();

const addTagDisabled = computed(() => props.classification?.disabled === true);
</script>

<template>
  <section class="flex min-h-0 flex-col bg-background px-4 py-4">
    <div class="grid gap-2" v-if="classification">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex min-w-0 items-center gap-2">
          <Button aria-label="切换分类菜单" size="icon-sm" type="button" variant="ghost" @click="emit('toggleSidebar')">
            <MenuIcon class="size-5" />
          </Button>
          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-2">
              <h1 class="truncate text-lg font-semibold" :title="categoryDisplayName(classification)">
                {{ categoryDisplayName(classification) }}
              </h1>
            </div>
          </div>
        </div>

        <div class="flex items-center gap-2">
          <Button size="sm" type="button" :disabled="addTagDisabled" @click="emit('addTag')">
            <PlusIcon class="size-4" />
            新增标签
          </Button>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2 pl-1">
        <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline" v-if="isSystemProvider(classification)">系统</Badge>
        <Badge class="h-6 px-2 leading-5 rounded-lg" variant="secondary" v-if="classification.mutuallyExclusive">互斥</Badge>
        <CategoryStatusBadge disabled v-if="classification.disabled" />
        <p class="truncate text-[13px] text-muted-foreground" :title="classification.name">
          编码：{{ classification.name }}
          <span v-if="classification.version"> · v{{ classification.version }}</span>
        </p>
      </div>
      <div class="max-w-4xl whitespace-pre-wrap text-sm leading-6 text-muted-foreground ml-1">
        <span v-html="classification.description || '暂无描述'"></span>
      </div>
    </div>

    <div class="grid gap-4" v-else>
      <div class="flex items-center gap-2">
        <MenuIcon class="size-5 shrink-0 cursor-pointer text-muted-foreground hover:text-primary" @click="emit('toggleSidebar')" />
        <h1 class="text-xl font-semibold">分类详情</h1>
      </div>
      <div class="rounded-md border border-dashed p-8 text-center text-sm text-muted-foreground">请先选择或创建分类</div>
    </div>
  </section>
</template>
