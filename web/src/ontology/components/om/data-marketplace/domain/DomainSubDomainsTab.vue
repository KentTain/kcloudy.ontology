<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { GlobeIcon } from "lucide-vue-next";
import { computed, h, watch } from "vue";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { type Domain, metadataClient, type SuccessExtra, type TagLabel } from "@/ontology/api/om";
import DomainTypeBadge from "./DomainTypeBadge.vue";
import {
  domainDisplayName,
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
  addSubDomain: [value: Domain];
  delete: [value: Domain];
  edit: [value: Domain];
}>();

const currentDomainFqn = computed(
  () => props.domainFqn || (props.domain ? getDomainFqn(props.domain) : "")
);
const sectionClass = computed(() => [
  "flex h-full min-h-0 flex-1 flex-col overflow-hidden pb-4",
  props.mode === "standalone" ? "px-0" : "px-4",
]);

const columns: ColumnDef<Domain>[] = [
  {
    cell: ({ row }) => renderName(row.original),
    header: "子域",
    id: "name",
    size: 220,
  },
  {
    cell: ({ row }) => renderOwners(row.original),
    header: "所有者",
    id: "owners",
    size: 160,
  },
  {
    cell: ({ row }) => h(DomainTypeBadge, { type: row.original.domainType }),
    header: "域类型",
    id: "domainType",
    size: 120,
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
    size: 120,
  },
];

const subDomainAlonTable = useDataTable<Domain>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  enabled: () => Boolean(currentDomainFqn.value),
  remoteFetchFn: fetchRows,
});

watch(currentDomainFqn, () => {
  void subDomainAlonTable.refresh(true);
});

defineExpose({
  refresh: subDomainAlonTable.refresh,
  updateDomain,
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<Domain[]>> {
  if (!currentDomainFqn.value) {
    return { data: [], page, page_size, total: 0 };
  }
  const response = await metadataClient.api.domain.listDomainHierarchy({
    directChildrenOf: currentDomainFqn.value,
    limit: page_size,
    page,
    signal,
  });
  return {
    data: response.items,
    page,
    page_size,
    total: response.total,
  };
}

function renderName(domain: Domain) {
  const name = domainDisplayName(domain);
  const fqn = getDomainFqn(domain);
  const subtitle = fqn && fqn !== name ? fqn : "";

  return h("div", { class: "flex min-w-0 items-center gap-2" }, [
    h(
      "div",
      {
        class:
          "flex size-8 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary",
      },
      [h(GlobeIcon, { class: "size-4" })]
    ),
    h("div", { class: "min-w-0" }, [
      h(
        "div",
        {
          class: "truncate font-medium text-foreground",
          title: name,
        },
        name
      ),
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

function updateDomain(updatedDomain: Domain) {
  subDomainAlonTable.setData((domains) => replaceDomainInList(domains, updatedDomain));
}

function replaceDomainInList(domains: Domain[], updatedDomain: Domain) {
  let changed = false;
  const nextDomains = domains.map((domain) => {
    if (!isSameDomain(domain, updatedDomain)) {
      return domain;
    }
    changed = true;
    return mergeDomainForTable(domain, updatedDomain);
  });
  return changed ? nextDomains : domains;
}

function isSameDomain(left: Domain, right: Domain) {
  const leftFqn = getDomainFqn(left);
  const rightFqn = getDomainFqn(right);
  return Boolean(
    (left.id && right.id && left.id === right.id) || (leftFqn && rightFqn && leftFqn === rightFqn)
  );
}

function mergeDomainForTable(current: Domain, updated: Domain) {
  return {
    ...current,
    ...updated,
    children: updated.children ?? current.children,
    childrenCount: updated.childrenCount ?? current.childrenCount,
    parent: updated.parent ?? current.parent,
  };
}

function renderOwners(domain: Domain) {
  const owners = domain.owners?.length ? domain.owners : domain.owner ? [domain.owner] : [];
  return renderCompactBadgeList(
    owners.map((owner) => ({
      key: owner.id ?? owner.fullyQualifiedName ?? owner.name ?? entityDisplayName(owner),
      label: entityDisplayName(owner),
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

function renderActions(domain: Domain) {
  return h("div", { class: "flex items-center gap-2" }, [
    h(Button, { class: "p-0", onClick: () => emit("edit", domain), variant: "link" }, () => "编辑"),
    h(
      Button,
      {
        class: "p-0 text-destructive",
        onClick: () => emit("delete", domain),
        variant: "link",
      },
      () => "删除"
    ),
  ]);
}
</script>

<template>
  <section :class="sectionClass">
    <div class="mb-3 flex shrink-0 items-center justify-between">
      <div>
        <h3 class="text-sm font-semibold">子域</h3>
        <p class="text-xs text-muted-foreground">直接挂载在当前域下的子域。</p>
      </div>
      <Button size="sm" type="button" v-if="domain" @click="emit('addSubDomain', domain)">新增子域</Button>
    </div>
    <div class="min-h-0 flex-1 overflow-hidden">
      <DataTable fixed-layout :data-table="subDomainAlonTable" />
    </div>
  </section>
</template>
