<template>
  <main class="h-full min-h-0 bg-background" :class="props.contained ? 'overflow-hidden' : 'overflow-y-auto'">
    <div class="mx-auto flex w-full min-w-0 flex-col gap-4 p-4 pb-4 md:p-5 md:pb-5" :class="props.contained ? 'h-full min-h-0' : 'min-h-full'">
      <slot name="header" />
      <section class="flex flex-col" :class="props.contained ? 'min-h-0 flex-1' : undefined">
        <slot />
      </section>
    </div>
  </main>
</template>

<script lang="ts" setup>
const props = withDefaults(
  defineProps<{
    contained?: boolean;
  }>(),
  {
    contained: false,
  }
);

defineOptions({
  name: "ServiceDetailShell",
});

void props;
</script>
