<template>
  <main class="h-full min-h-0 overflow-y-auto bg-background">
    <div class="mx-auto flex min-h-full w-full min-w-0 flex-col gap-5 p-4 md:p-6">
      <div class="flex min-h-80 items-center justify-center" v-if="loading">
        <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
      </div>

      <div class="flex min-h-80 items-center justify-center text-center" v-else-if="errorMessage">
        <div>
          <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
          <h1 class="mt-3 text-base font-semibold">API Collection 加载失败</h1>
          <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
        </div>
      </div>

      <template v-else-if="collection">
        <header class="flex flex-col gap-4 border-b pb-5 md:flex-row md:items-start md:justify-between">
          <div class="flex min-w-0 items-start gap-3">
            <div class="flex size-12 shrink-0 items-center justify-center rounded-lg border bg-primary/10 text-primary">
              <CodeXmlIcon class="size-6" />
            </div>
            <div class="min-w-0 space-y-2">
              <div class="flex flex-wrap items-center gap-2">
                <h1 class="break-words text-xl font-semibold tracking-normal">{{ displayName }}</h1>
                <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary" v-if="collection.deleted">已删除</Badge>
                <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline" v-if="tierLabel !== '-'">{{ tierLabel }}</Badge>
                <Badge class="h-6 rounded-lg border-transparent bg-emerald-600 px-2 leading-5 text-white" variant="outline" v-if="certificationLabel">
                  {{ certificationLabel }}
                </Badge>
              </div>
              <p class="break-all text-xs text-muted-foreground">{{ collection.fullyQualifiedName || collection.name }}</p>
            </div>
          </div>
          <Button as-child variant="outline" v-if="serviceRoute">
            <RouterLink :to="serviceRoute">返回 API 服务</RouterLink>
          </Button>
        </header>

        <section class="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
          <div class="grid gap-4">
            <div class="rounded-lg border bg-background">
              <div class="border-b bg-muted/60 px-4 py-3">
                <h2 class="text-sm font-medium">基础信息</h2>
              </div>
              <div class="grid md:grid-cols-2">
                <InfoRow label="服务" :value="serviceName">
                  <RouterLink class="font-medium hover:text-primary hover:underline" v-if="serviceRoute" :to="serviceRoute">
                    {{ serviceName }}
                  </RouterLink>
                </InfoRow>
                <InfoRow label="端点数量" :value="String(collection.apiEndpoints?.length ?? 0)" />
                <InfoRow label="端点 URL" multiline :value="collection.endpointURL || '-'" />
                <InfoRow label="更新时间" :value="formatDateTime(collection.updatedAt)" />
                <InfoRow label="更新人" :value="collection.updatedBy || '-'" />
              </div>
            </div>

            <div class="rounded-lg border bg-background p-4">
              <h2 class="text-sm font-medium">描述</h2>
              <p class="mt-3 whitespace-pre-wrap break-words text-sm leading-6 text-muted-foreground">
                {{ description || "暂无描述" }}
              </p>
            </div>
          </div>

          <div class="grid content-start gap-4">
            <ReferencePanel title="所有者" :items="collection.owners" />
            <ReferencePanel title="域" :items="collection.domains" />
            <ReferencePanel title="数据产品" :items="collection.dataProducts" />
            <div class="rounded-lg border bg-background p-4">
              <h2 class="text-sm font-medium">标签</h2>
              <div class="mt-3 flex flex-wrap gap-1.5" v-if="classificationTags.length">
                <Badge
                  class="h-6 max-w-full rounded-lg px-2 leading-5"
                  variant="outline"
                  v-for="tag in classificationTags"
                  :key="tag.tagFQN || tag.name || tag.displayName">
                  <span class="truncate">{{ tagLabel(tag) }}</span>
                </Badge>
              </div>
              <p class="mt-3 text-sm text-muted-foreground" v-else>-</p>
            </div>
          </div>
        </section>
      </template>
    </div>
  </main>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, CodeXmlIcon, Loader2Icon } from "lucide-vue-next";
import { computed, defineComponent, h, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  type ApiCollectionEntity,
  metadataClient,
  type SettingsEntityReference,
} from "@/ontology/api/om";
import {
  apiCollectionCertificationTag,
  apiCollectionClassificationTags,
  apiCollectionDisplayName,
  apiCollectionTierLabel,
} from "@/ontology/components/om/settings/services/common/api-collections/api-collection-utils";
import {
  decodeFqnRouteParam,
  encodeFqnRouteParam,
  formatDateTime,
  stripHtml,
  tagLabel,
} from "@/ontology/components/om/settings/services/common/service-detail/service-detail-utils";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";

defineOptions({
  name: "ApiCollectionDetailPage",
});

const route = useRoute();
const loading = ref(false);
const errorMessage = ref("");
const collection = ref<ApiCollectionEntity>();
let loadId = 0;

const fqn = computed(() => decodeFqnRouteParam(route.params.fqn));
const displayName = computed(() =>
  collection.value ? apiCollectionDisplayName(collection.value) : fqn.value
);
const description = computed(() => stripHtml(collection.value?.description));
const serviceName = computed(
  () =>
    collection.value?.service?.displayName ||
    collection.value?.service?.name ||
    collection.value?.service?.fullyQualifiedName ||
    "-"
);
const serviceRoute = computed(() => {
  const serviceFqn = collection.value?.service?.fullyQualifiedName;
  return serviceFqn ? `/ontology/settings/service/api/${encodeFqnRouteParam(serviceFqn)}` : "";
});
const tierLabel = computed(() =>
  collection.value ? apiCollectionTierLabel(collection.value) : "-"
);
const certificationLabel = computed(() => {
  const tag = collection.value ? apiCollectionCertificationTag(collection.value) : undefined;
  return tag ? tagLabel(tag) : "";
});
const classificationTags = computed(() =>
  collection.value ? apiCollectionClassificationTags(collection.value) : []
);

const InfoRow = defineComponent({
  props: {
    label: { required: true, type: String },
    multiline: Boolean,
    value: { default: "-", type: String },
  },
  setup(props, { slots }) {
    return () =>
      h(
        "div",
        {
          class: [
            "flex min-w-0 items-start justify-between gap-4 border-border/70 px-4 py-3",
            props.multiline ? "md:col-span-2" : "border-b md:odd:border-r",
          ],
        },
        [
          h(
            "p",
            { class: "shrink-0 text-[13px] font-medium text-muted-foreground" },
            `${props.label}:`
          ),
          slots.default
            ? h(
                "div",
                {
                  class: props.multiline
                    ? "min-w-0 flex-1 break-all text-right text-sm leading-6"
                    : "min-w-0 flex-1 truncate text-right text-sm",
                },
                slots.default()
              )
            : h(
                "p",
                {
                  class: props.multiline
                    ? "min-w-0 flex-1 break-all text-right text-sm leading-6"
                    : "min-w-0 flex-1 truncate text-right text-sm",
                },
                props.value
              ),
        ]
      );
  },
});

const ReferencePanel = defineComponent({
  props: {
    items: {
      default: () => [],
      type: Array as () => SettingsEntityReference[],
    },
    title: { required: true, type: String },
  },
  setup(props) {
    return () =>
      h("div", { class: "rounded-lg border bg-background p-4" }, [
        h("h2", { class: "text-sm font-medium" }, props.title),
        props.items.length
          ? h(
              "div",
              { class: "mt-3 flex flex-wrap gap-1.5" },
              props.items.map((item) =>
                h(
                  Badge,
                  {
                    class: "h-6 max-w-full rounded-lg px-2 leading-5",
                    variant: "secondary",
                  },
                  () => item.displayName || item.name || item.fullyQualifiedName || "-"
                )
              )
            )
          : h("p", { class: "mt-3 text-sm text-muted-foreground" }, "-"),
      ]);
  },
});

watch(
  fqn,
  async (value) => {
    const currentLoadId = ++loadId;
    if (!value) {
      collection.value = undefined;
      errorMessage.value = "API Collection FQN 不合法";
      return;
    }

    loading.value = true;
    errorMessage.value = "";
    try {
      const response = await metadataClient.api.settingsServices.getApiCollectionByFqn(value, {
        fields: "owners,tags,domains,dataProducts,certification,apiEndpoints,service",
        include: "all",
        includeRelations: "owners:non-deleted,experts:non-deleted",
      });
      if (currentLoadId === loadId) {
        collection.value = response;
      }
    } catch (error) {
      if (currentLoadId === loadId) {
        collection.value = undefined;
        errorMessage.value = error instanceof Error ? error.message : "API Collection 加载失败";
      }
    } finally {
      if (currentLoadId === loadId) {
        loading.value = false;
      }
    }
  },
  { immediate: true }
);

useAppBreadcrumbs(() => [
  { label: "连接库", to: "/ontology/connections" },
  { label: "APIs", to: "/ontology/connections?type=api" },
  ...(collection.value?.service?.fullyQualifiedName
    ? [
        {
          label: serviceName.value,
          to: `/ontology/settings/service/api/${encodeFqnRouteParam(collection.value.service.fullyQualifiedName)}`,
        },
      ]
    : []),
  { label: displayName.value },
]);

void [
  AlertTriangleIcon,
  Button,
  CodeXmlIcon,
  InfoRow,
  Loader2Icon,
  ReferencePanel,
  RouterLink,
  classificationTags,
  certificationLabel,
  description,
  formatDateTime,
  serviceRoute,
  tierLabel,
];
</script>
