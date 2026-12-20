<script lang="ts" setup>
import {
  ArrowDownAZIcon,
  ArrowUpAZIcon,
  EyeIcon,
  EyeOffIcon,
  RefreshCwIcon,
  SearchIcon,
  SettingsIcon,
} from "lucide-vue-next";
import type { AcceptableValue } from "reka-ui";
import { computed } from "vue";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { assetSortOptions, exploreAssetEntityTypes } from "./asset-manager-config";
import type {
  AssetColumnVisibility,
  AssetEntityType,
  AssetSortOrder,
  AssetTableColumnId,
} from "./asset-manager-types";

const props = withDefaults(
  defineProps<{
    allowedEntityTypes?: AssetEntityType[];
    columnVisibility?: AssetColumnVisibility;
    entityType: AssetEntityType | "all";
    includeDeleted: boolean;
    keyword: string;
    showFilters?: boolean;
    showSearch?: boolean;
    sortField: string;
    sortOrder: AssetSortOrder;
  }>(),
  {
    allowedEntityTypes: () => exploreAssetEntityTypes,
    columnVisibility: () => ({}),
    showFilters: true,
    showSearch: true,
  }
);

const emit = defineEmits<{
  refresh: [];
  "update:columnVisibility": [value: AssetColumnVisibility];
  "update:entityType": [value: AssetEntityType | "all"];
  "update:includeDeleted": [value: boolean];
  "update:keyword": [value: string];
  "update:sortField": [value: string];
  "update:sortOrder": [value: AssetSortOrder];
}>();

const configurableColumns = [
  { label: "类型", value: "type" },
  { label: "描述", value: "description" },
  { label: "服务 / 层级", value: "service" },
  { label: "所有者", value: "owners" },
  { label: "域", value: "domains" },
  { label: "术语", value: "glossaryTerms" },
  { label: "标签", value: "tags" },
  { label: "认证", value: "certification" },
] as const satisfies ReadonlyArray<{ label: string; value: AssetTableColumnId }>;

const allColumnsVisible = computed(() =>
  configurableColumns.every((column) => isColumnVisible(column.value))
);

function updateSortField(value: AcceptableValue) {
  if (typeof value === "string") {
    emit("update:sortField", value);
  }
}

function toggleSortOrder(value: AssetSortOrder) {
  emit("update:sortOrder", value === "asc" ? "desc" : "asc");
}

function isColumnVisible(columnId: AssetTableColumnId) {
  return props.columnVisibility[columnId] !== false;
}

function toggleColumnVisibility(columnId: AssetTableColumnId) {
  emit("update:columnVisibility", {
    ...props.columnVisibility,
    [columnId]: !isColumnVisible(columnId),
  });
}

function toggleAllColumns() {
  const nextVisibility = { ...props.columnVisibility };
  for (const column of configurableColumns) {
    nextVisibility[column.value] = !allColumnsVisible.value;
  }
  emit("update:columnVisibility", nextVisibility);
}

void [
  ArrowDownAZIcon,
  ArrowUpAZIcon,
  Button,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  EyeIcon,
  EyeOffIcon,
  Input,
  RefreshCwIcon,
  SearchIcon,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  allColumnsVisible,
  assetSortOptions,
  configurableColumns,
  isColumnVisible,
  toggleAllColumns,
  toggleColumnVisibility,
  toggleSortOrder,
  updateSortField,
];
</script>

<template>
  <div class="flex shrink-0 flex-wrap items-center justify-between gap-2 flex-1">
    <div class="flex min-w-0 flex-1 flex-wrap items-center gap-2">
      <form class="relative w-full sm:w-60" v-if="showSearch" @submit.prevent="emit('refresh')">
        <SearchIcon class="absolute top-2.5 left-2 size-4 text-muted-foreground" />
        <Input class="pl-8" placeholder="搜索名称、描述" :model-value="keyword" @update:model-value="emit('update:keyword', String($event))" />
      </form>
    </div>

    <div class="flex shrink-0 items-center gap-2">
      <Select :model-value="sortField" @update:model-value="updateSortField">
        <SelectTrigger class="h-9 w-full bg-background sm:w-28">
          <SelectValue placeholder="排序字段" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem v-for="option in assetSortOptions" :key="option.value" :value="option.value">
            {{ option.label }}
          </SelectItem>
        </SelectContent>
      </Select>

      <Button
        size="icon"
        type="button"
        variant="outline"
        :aria-label="sortOrder === 'asc' ? '切换为降序' : '切换为升序'"
        :title="sortOrder === 'asc' ? '当前升序，点击切换为降序' : '当前降序，点击切换为升序'"
        @click="toggleSortOrder(sortOrder)">
        <ArrowUpAZIcon class="size-4" v-if="sortOrder === 'desc'" />
        <ArrowDownAZIcon class="size-4" v-else />
      </Button>

      <Button aria-label="刷新资产列表" type="button" variant="outline" @click="emit('refresh')">
        <RefreshCwIcon class="size-4" />
      </Button>

      <DropdownMenu>
        <DropdownMenuTrigger as-child>
          <Button aria-label="设置显示列" size="icon" type="button" variant="outline">
            <SettingsIcon class="size-4" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="w-52 p-2">
          <DropdownMenuLabel class="flex items-center justify-between px-2 py-2">
            <span class="text-muted-foreground">列</span>
            <button class="text-sm font-normal text-primary hover:underline" type="button" @click.stop="toggleAllColumns">
              {{ allColumnsVisible ? "隐藏全部" : "查看全部" }}
            </button>
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem class="py-2" v-for="column in configurableColumns" :key="column.value" @select.prevent="toggleColumnVisibility(column.value)">
            <span>{{ column.label }}</span>
            <EyeIcon class="ml-auto size-4 text-foreground" v-if="isColumnVisible(column.value)" />
            <EyeOffIcon class="ml-auto size-4" v-else />
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  </div>
</template>
