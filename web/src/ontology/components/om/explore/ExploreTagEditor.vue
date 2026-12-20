<script lang="ts" setup>
import { CheckIcon, PencilIcon, XIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { TagLabel } from "@/ontology/api/om/schemas";

const props = defineProps<{
  disabled?: boolean;
  items: TagLabel[];
  source: "Classification" | "Glossary";
  title: string;
}>();

const emit = defineEmits<{
  save: [items: TagLabel[]];
}>();

const editing = ref(false);
const text = ref("");

const placeholder = computed(() =>
  props.source === "Glossary"
    ? "例如: Glossary.TermA, Glossary.TermB"
    : "例如: PII.Sensitive, Tier.Tier1"
);

watch(
  () => props.items,
  (items) => {
    text.value = items.map((item) => item.tagFQN).join(", ");
  },
  { immediate: true }
);

function nameOf(tag: TagLabel) {
  return tag.name || tag.tagFQN;
}

function save() {
  const nextItems = text.value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean)
    .map((tagFQN) => ({
      labelType: "Manual",
      source: props.source,
      state: "Confirmed",
      tagFQN,
    }));

  emit("save", nextItems);
  editing.value = false;
}
</script>

<template>
  <section class="grid gap-2 rounded-md border p-3">
    <div class="flex items-center justify-between gap-2">
      <h3 class="text-sm font-medium">{{ title }}</h3>
      <div class="flex gap-1">
        <Button size="icon-sm" type="button" variant="ghost" v-if="!editing" :disabled="disabled" @click="editing = true">
          <PencilIcon class="size-4" />
        </Button>
        <template v-else>
          <Button size="icon-sm" type="button" variant="ghost" :disabled="disabled" @click="save">
            <CheckIcon class="size-4" />
          </Button>
          <Button size="icon-sm" type="button" variant="ghost" :disabled="disabled" @click="editing = false">
            <XIcon class="size-4" />
          </Button>
        </template>
      </div>
    </div>

    <Input v-if="editing" v-model="text" :disabled="disabled" :placeholder="placeholder" />
    <div class="flex min-h-8 flex-wrap gap-1" v-else>
      <Badge variant="secondary" v-for="item in items" :key="item.tagFQN">{{ nameOf(item) }}</Badge>
      <span class="text-sm text-muted-foreground" v-if="items.length === 0">未设置</span>
    </div>
  </section>
</template>
