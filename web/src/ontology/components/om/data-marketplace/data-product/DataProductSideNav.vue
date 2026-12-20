<template>
  <aside class="flex h-full w-75 min-w-0 flex-col overflow-hidden rounded-lg bg-background shadow-xs">
    <div class="border-b px-4 py-3" ref="sideNavRoot">
      <div class="relative" v-if="searchOpen">
        <SearchIcon class="absolute top-2.5 left-2 size-4 text-muted-foreground" />
        <Input class="pl-8" placeholder="搜索数据产品名称" v-model="keyword" />
      </div>
      <div class="flex h-9 items-center justify-between gap-2" v-else>
        <div class="min-w-0">
          <div class="font-medium">数据产品</div>
          <div class="mt-1 text-xs text-muted-foreground">选择数据产品查看详情</div>
        </div>
        <div class="flex shrink-0 items-center gap-1">
          <Button aria-label="搜索数据产品" size="icon-sm" type="button" variant="ghost" @click="openSearch">
            <SearchIcon class="size-4" />
          </Button>
          <Button aria-label="新增数据产品" size="icon-sm" type="button" variant="ghost" :disabled="deleting" @click="emit('add')">
            <PlusIcon class="size-4" />
          </Button>
          <Button aria-label="刷新数据产品列表" size="icon-sm" type="button" variant="ghost" :disabled="deleting" @click="fetchProducts()">
            <RefreshCwIcon class="size-4" :class="{ 'animate-spin': listLoading }" />
          </Button>
        </div>
      </div>
    </div>

    <div class="flex shrink-0 items-center gap-1 border-b px-4 py-2 text-xs text-muted-foreground" v-if="searchLoading">
      <Loader2Icon class="size-3.5 animate-spin" />
      搜索中
    </div>

    <div class="data-product-side-nav-scroll min-h-0 flex-1 overflow-y-auto overflow-x-hidden p-3">
      <div aria-hidden="true" class="grid gap-1" v-if="listLoading">
        <div class="flex w-full min-w-0 items-center gap-1 overflow-hidden rounded-md pr-1" v-for="(row, index) in skeletonRows" :key="index">
          <div class="flex min-w-0 flex-1 items-center gap-3 overflow-hidden px-2 py-2">
            <Skeleton class="size-8 shrink-0 rounded-md" />
            <div class="min-w-0 flex-1 space-y-2 overflow-hidden">
              <Skeleton :class="cn('h-4 max-w-full', row.titleWidth)" />
              <Skeleton :class="cn('h-3 max-w-full', row.metaWidth)" />
            </div>
          </div>
          <Skeleton class="size-8 shrink-0 rounded-md opacity-70" />
        </div>
      </div>

      <div class="rounded-md border border-dashed p-6 text-center text-sm text-muted-foreground" v-else-if="products.length === 0">
        {{ keyword.trim() ? "未找到匹配数据产品" : "暂无数据产品" }}
      </div>

      <nav class="grid min-w-0 gap-1 overflow-hidden" v-else>
        <div
          v-for="product in products"
          :key="product.id ?? dataProductFqn(product)"
          :class="cn(
            'group flex w-full min-w-0 max-w-full items-center gap-1 overflow-hidden rounded-md pr-1 transition hover:bg-accent hover:text-accent-foreground',
            selectedFqn === dataProductFqn(product) ? 'bg-accent text-accent-foreground' : 'text-muted-foreground',
          )">
          <button
            class="flex min-w-0 flex-1 items-center gap-3 overflow-hidden px-2 py-2 text-left text-sm"
            type="button"
            @click="emit('select', dataProductFqn(product))">
            <div class="flex size-8 shrink-0 items-center justify-center rounded-md bg-muted">
              <PackageIcon class="size-4" />
            </div>
            <span class="min-w-0 flex-1 overflow-hidden">
              <SmartTooltip
                class="block w-full min-w-0 max-w-full overflow-hidden truncate whitespace-nowrap font-medium text-foreground"
                only-ellipsis-open
                :content="dataProductDisplayName(product)">
                {{ dataProductDisplayName(product) }}
              </SmartTooltip>
              <span class="mt-1 flex min-w-0 max-w-full items-center gap-2 overflow-hidden">
                <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline" v-if="product.deleted">已删除</Badge>
                <span class="min-w-0 truncate text-xs text-muted-foreground">{{ dataProductFqn(product) }}</span>
                <span class="min-w-0 truncate text-xs text-muted-foreground" v-if="ownerName(product)">{{ ownerName(product) }}</span>
              </span>
            </span>
          </button>

          <DropdownMenu :modal="false">
            <DropdownMenuTrigger as-child>
              <Button
                aria-label="更多操作"
                class="shrink-0 opacity-0 transition-opacity group-hover:opacity-100 data-[state=open]:opacity-100"
                size="icon-sm"
                type="button"
                variant="ghost">
                <MoreHorizontalIcon class="size-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" class="w-32">
              <DropdownMenuItem @click.stop="emit('edit', product)">
                <EditIcon class="size-4" />
                编辑
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" :disabled="!product.id || deleting" @click.stop="emit('delete', product)">
                <Trash2Icon class="size-4" />
                删除
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </nav>
    </div>
  </aside>
</template>

<script lang="ts" setup>
import { onClickOutside, watchDebounced } from "@vueuse/core";
import {
  EditIcon,
  Loader2Icon,
  MoreHorizontalIcon,
  PackageIcon,
  PlusIcon,
  RefreshCwIcon,
  SearchIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { onMounted, ref } from "vue";
import { toast } from "vue-sonner";
import { SmartTooltip } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { type DataProduct, metadataClient } from "@/ontology/api/om";
import {
  dataProductDisplayName,
  dataProductFqn,
  referenceDisplayName,
} from "./data-product-detail-types";

const props = defineProps<{
  /** 单行删除进行中：锁定操作（父级维护） */
  deleting?: boolean;
  /** 当前选中产品 FQN（URL 派生，由父级传入） */
  selectedFqn?: string;
}>();

const emit = defineEmits<{
  add: [];
  delete: [product: DataProduct];
  edit: [product: DataProduct];
  /** 列表数据变化（父级用于「自动选中第一个」） */
  "rows-change": [products: DataProduct[]];
  select: [fqn: string];
}>();

/** 不分页：单次全量拉取（后端列表上限 1000） */
const FETCH_LIMIT = 1000;
const skeletonRows = [
  { metaWidth: "w-20", titleWidth: "w-32" },
  { metaWidth: "w-28", titleWidth: "w-40" },
  { metaWidth: "w-16", titleWidth: "w-28" },
  { metaWidth: "w-24", titleWidth: "w-36" },
  { metaWidth: "w-18", titleWidth: "w-30" },
  { metaWidth: "w-28", titleWidth: "w-36" },
];

const products = ref<DataProduct[]>([]);
const listLoading = ref(false);
const searchLoading = ref(false);
const keyword = ref("");
const searchOpen = ref(false);
const sideNavRoot = ref<HTMLElement>();
let requestSequence = 0;

onClickOutside(sideNavRoot, () => {
  if (!searchOpen.value) {
    return;
  }
  keyword.value = "";
  searchOpen.value = false;
  void fetchProducts();
});

watchDebounced(
  keyword,
  () => {
    void fetchProducts();
  },
  { debounce: 300, maxWait: 800 }
);

onMounted(() => {
  void fetchProducts();
});

async function fetchProducts() {
  const query = keyword.value.trim();
  const sequence = ++requestSequence;
  if (query) {
    searchLoading.value = true;
  } else {
    listLoading.value = true;
  }
  try {
    const response = await metadataClient.api.dataProduct.listDataProducts({
      deleted: false,
      page: 1,
      query,
      size: FETCH_LIMIT,
    });
    if (sequence !== requestSequence) {
      return;
    }
    products.value = response.items;
    emit("rows-change", products.value);
  } catch (error) {
    if (sequence === requestSequence && !isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "数据产品列表加载失败");
    }
  } finally {
    if (sequence === requestSequence) {
      listLoading.value = false;
      searchLoading.value = false;
    }
  }
}

function openSearch() {
  searchOpen.value = true;
}

function ownerName(product: DataProduct) {
  return referenceDisplayName(product.owners?.[0]);
}

defineExpose({
  /** 删除/保存成功后由父级调用重取列表 */
  refresh: fetchProducts,
});

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}
</script>

<style scoped>
.data-product-side-nav-scroll {
  scrollbar-width: none;
}

.data-product-side-nav-scroll::-webkit-scrollbar {
  width: 0;
  height: 0;
}

.data-product-side-nav-scroll:hover {
  scrollbar-color: #ccc transparent;
  scrollbar-width: thin;
}

.data-product-side-nav-scroll:hover::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

.data-product-side-nav-scroll:hover::-webkit-scrollbar-track {
  background: transparent;
}
</style>
