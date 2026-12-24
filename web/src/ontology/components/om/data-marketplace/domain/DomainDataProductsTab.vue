<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { watchDebounced } from "@vueuse/core";
import { BoxIcon, SearchIcon } from "lucide-vue-next";
import { computed, h, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  type DataProduct,
  type Domain,
  type EntityReference,
  metadataClient,
  type SuccessExtra,
  type TagLabel,
} from "@/ontology/api/om";
import {
  buildDomainScopedDataProductFilter,
  entityDisplayName,
  domainFqn as getDomainFqn,
  splitDomainTags,
  tagDisplayName,
} from "./domain-utils";

const props = defineProps<{
  domain?: Domain;
  domainFqn?: string;
  mode?: "split" | "standalone";
}>();

const emit = defineEmits<{
  refresh: [];
}>();

const keyword = ref("");
const currentDomainFqn = computed(
  () => props.domainFqn || (props.domain ? getDomainFqn(props.domain) : "")
);
const sectionClass = computed(() => [
  "flex h-full min-h-0 flex-1 flex-col overflow-hidden pb-4",
  props.mode === "standalone" ? "px-0" : "px-4",
]);

const columns: ColumnDef<DataProduct>[] = [
  {
    cell: ({ row }) => renderName(row.original),
    header: "数据产品",
    id: "name",
    size: 220,
  },
  {
    cell: ({ row }) => renderReferences(row.original.owners),
    header: "所有者",
    id: "owners",
    size: 160,
  },
  {
    cell: ({ row }) => renderReferences(row.original.experts),
    header: "专家",
    id: "experts",
    size: 160,
  },
  {
    cell: ({ row }) => renderTags(splitDomainTags(row.original.tags).glossaryTerms),
    header: "术语",
    id: "glossary",
    size: 160,
  },
  {
    cell: ({ row }) => renderTags(splitDomainTags(row.original.tags).classificationTags),
    header: "标签",
    id: "tags",
    size: 160,
  },
  {
    cell: ({ row }) => renderActions(row.original),
    header: "操作",
    id: "actions",
    size: 96,
  },
];

const dataProductAlonTable = useDataTable<DataProduct>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  enabled: () => Boolean(currentDomainFqn.value),
  remoteFetchFn: fetchRows,
});

watch(currentDomainFqn, () => {
  keyword.value = "";
  void dataProductAlonTable.refresh(true);
});

watchDebounced(
  keyword,
  () => {
    void dataProductAlonTable.refresh(true);
  },
  { debounce: 300, maxWait: 800 }
);

defineExpose({
  refresh: dataProductAlonTable.refresh,
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<DataProduct[]>> {
  if (!currentDomainFqn.value) {
    return { data: [], page, page_size, total: 0 };
  }
  try {
    const response = await metadataClient.api.dataProduct.listDataProductsByDomain({
      deleted: false,
      page,
      query: keyword.value.trim(),
      queryFilter: buildDomainScopedDataProductFilter(currentDomainFqn.value),
      signal,
      size: page_size,
    });
    return {
      data: response.items,
      page,
      page_size,
      total: response.total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "域数据产品加载失败");
    }
    throw error;
  }
}

async function deleteDataProduct(dataProduct: DataProduct) {
  if (!dataProduct.id) {
    toast.error("缺少数据产品 ID，无法删除");
    return;
  }
  try {
    await metadataClient.api.dataProduct.deleteDataProduct(dataProduct.id, {
      hardDelete: true,
      recursive: false,
    });
    toast.success("数据产品已删除");
    await dataProductAlonTable.refresh();
    emit("refresh");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "数据产品删除失败");
  }
}

function renderName(dataProduct: DataProduct) {
  const name = entityDisplayName(dataProduct);
  const subtitle =
    dataProduct.fullyQualifiedName && dataProduct.fullyQualifiedName !== name
      ? dataProduct.fullyQualifiedName
      : "";
  return h("div", { class: "flex min-w-0 items-center gap-2" }, [
    h(
      "div",
      {
        class:
          "flex size-8 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary",
      },
      [h(BoxIcon, { class: "size-4" })]
    ),
    h("div", { class: "min-w-0" }, [
      h("div", { class: "truncate font-medium text-foreground", title: name }, name),
      subtitle
        ? h(
            "div",
            {
              class: "mt-0.5 truncate text-xs text-muted-foreground",
              title: subtitle,
            },
            subtitle
          )
        : undefined,
    ]),
  ]);
}

function renderReferences(references: EntityReference[] = []) {
  return renderCompactBadgeList(
    references.map((reference) => ({
      key:
        reference.id ??
        reference.fullyQualifiedName ??
        reference.name ??
        entityDisplayName(reference),
      label: entityDisplayName(reference),
      variant: "outline",
    }))
  );
}

function renderTags(tags: TagLabel[] = []) {
  return renderCompactBadgeList(
    tags.map((tag) => ({
      key: tag.tagFQN,
      label: tagDisplayName(tag),
      variant: tag.source === "Glossary" ? "secondary" : "outline",
    }))
  );
}

function renderCompactBadgeList(
  items: Array<{
    key: string;
    label: string;
    variant: "outline" | "secondary";
  }>
) {
  if (!items.length) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  const [firstItem, ...restItems] = items;
  if (!firstItem) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return h(
    "div",
    {
      class: "flex max-w-56 min-w-0 items-center gap-1",
      title: items.map((item) => item.label).join("、"),
    },
    [
      h(
        Badge,
        {
          class: "max-w-40 justify-start truncate rounded-md",
          key: firstItem.key,
          variant: firstItem.variant,
        },
        () => firstItem.label
      ),
      restItems.length > 0
        ? h(
            SmartTooltip,
            {
              class: "shrink-0",
              content: escapeTooltipContent(items.map((item) => item.label).join("、")),
              contentClass: "max-w-sm",
            },
            () =>
              h(
                "span",
                { class: "cursor-default text-xs text-muted-foreground" },
                `+${restItems.length}`
              )
          )
        : undefined,
    ]
  );
}

function escapeTooltipContent(text: string) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderActions(dataProduct: DataProduct) {
  return h(
    Button,
    {
      class: "p-0 text-destructive",
      onClick: () => deleteDataProduct(dataProduct),
      variant: "link",
    },
    () => ["移除"]
  );
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}
</script>

<template>
  <section :class="sectionClass">
    <div class="mb-3 flex shrink-0 flex-wrap items-center justify-between gap-2">
      <form class="relative w-full sm:w-80" @submit.prevent="dataProductAlonTable.refresh(true)">
        <SearchIcon class="absolute top-2.5 left-2 size-4 text-muted-foreground" />
        <Input class="pl-8" placeholder="搜索数据产品" v-model="keyword" />
      </form>
    </div>
    <div class="min-h-0 flex-1 overflow-hidden">
      <DataTable fixed-layout :data-table="dataProductAlonTable" />
    </div>
  </section>
</template>
