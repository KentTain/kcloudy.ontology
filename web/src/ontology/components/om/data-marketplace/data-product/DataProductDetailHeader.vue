<script lang="ts" setup>
import {
  Loader2Icon,
  MegaphoneIcon,
  MenuIcon,
  MoreHorizontalIcon,
  PackageIcon,
  PlusIcon,
  SquarePenIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed } from "vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { DataProduct } from "@/ontology/api/om";
import {
  type DataProductDetailPermissions,
  dataProductDisplayName,
  dataProductFqn,
  getDataProductCertificationTag,
  getTierTag,
  tagDisplayName,
} from "./data-product-detail-types";

const props = withDefaults(
  defineProps<{
    dataProduct: DataProduct;
    deleting?: boolean;
    loading?: boolean;
    permissions: DataProductDetailPermissions;
    /** 列表合并页内嵌时提供侧栏开合入口（收起后仍可展开） */
    showSidebarToggle?: boolean;
    sideBarOpen?: boolean;
  }>(),
  {
    deleting: false,
    loading: false,
  }
);

const emit = defineEmits<{
  addAsset: [];
  announcement: [];
  delete: [];
  edit: [];
  "toggle-sidebar": [];
}>();

const title = computed(() => dataProductDisplayName(props.dataProduct));
const fqn = computed(() => dataProductFqn(props.dataProduct));
const tierLabel = computed(() => {
  const tag = getTierTag(props.dataProduct.tags);
  return tag ? tagDisplayName(tag) : "";
});
const certificationLabel = computed(() => {
  const tag = getDataProductCertificationTag(props.dataProduct);
  return tag ? tagDisplayName(tag) : "";
});
const description = computed(() => props.dataProduct.description?.replace(/<[^>]*>/g, " ").trim());

void [
  Badge,
  Button,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  Loader2Icon,
  MegaphoneIcon,
  MenuIcon,
  MoreHorizontalIcon,
  PackageIcon,
  PlusIcon,
  SquarePenIcon,
  Trash2Icon,
  emit,
  certificationLabel,
  description,
  fqn,
  title,
  tierLabel,
];
</script>

<template>
  <header class="shrink-0 space-y-4">
    <div class="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
      <div class="flex min-w-0 items-start gap-3">
        <Button
          v-if="showSidebarToggle"
          :aria-label="sideBarOpen ? '收起数据产品菜单' : '展开数据产品菜单'"
          size="icon-sm"
          type="button"
          variant="ghost"
          @click="emit('toggle-sidebar')">
          <MenuIcon class="size-5" />
        </Button>
        <div class="flex size-12 shrink-0 items-center justify-center rounded-lg border bg-background text-primary">
          <PackageIcon class="size-6" />
        </div>
        <div class="min-w-0 space-y-1.5">
          <div class="flex min-w-0 flex-wrap items-center gap-2">
            <h1 class="truncate text-xl font-semibold" :title="title">{{ title }}</h1>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary" v-if="dataProduct.deleted">已删除</Badge>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline" v-if="tierLabel">{{ tierLabel }}</Badge>
            <Badge class="h-6 rounded-lg border-transparent bg-emerald-600 px-2 leading-5 text-white" variant="outline" v-if="certificationLabel">
              {{ certificationLabel }}
            </Badge>
          </div>
          <p class="break-all text-xs text-muted-foreground">{{ fqn || "-" }}</p>
        </div>
      </div>

      <div class="flex shrink-0 flex-wrap items-center gap-2">
        <Button type="button" variant="default" :disabled="loading || deleting || !permissions.EditAll || dataProduct.deleted" @click="emit('edit')">
          <SquarePenIcon class="size-4" />
          编辑
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger :as-child="true">
            <Button aria-label="更多数据产品操作" type="button" variant="outline" :disabled="loading || deleting">
              <MoreHorizontalIcon class="size-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem :disabled="!permissions.EditAll || dataProduct.deleted || loading || deleting" @click="emit('addAsset')">
              <PlusIcon class="size-4" />
              添加资产
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="!permissions.ViewAll || dataProduct.deleted || loading || deleting" @click="emit('announcement')">
              <MegaphoneIcon class="size-4" />
              公告
            </DropdownMenuItem>
            <DropdownMenuItem variant="destructive" :disabled="!permissions.Delete || loading || deleting" @click="emit('delete')">
              <Loader2Icon class="size-4 animate-spin" v-if="deleting" />
              <Trash2Icon class="size-4" v-else />
              删除
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  </header>
</template>
