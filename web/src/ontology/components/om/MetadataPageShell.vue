<script lang="ts" setup>
defineProps<{
  description?: string;
  title: string;
}>();
</script>

<template>
  <main class="flex h-full min-h-0 flex-col overflow-auto bg-zinc-50/70">
    <section class="border-b bg-white px-6 py-6">
      <div class="mx-auto w-full max-w-7xl">
        <h1 class="text-2xl font-semibold text-zinc-950">{{ title }}</h1>
        <p class="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground" v-if="description">{{ description }}</p>
      </div>
    </section>
    <section class="mx-auto flex w-full max-w-7xl flex-1 items-center justify-center px-6 py-10">
      <div class="w-full rounded-lg border border-dashed bg-white px-8 py-14 text-center">
        <h2 class="text-lg font-medium text-zinc-900">{{ title }}</h2>
        <p class="mt-2 text-sm text-muted-foreground">暂无数据</p>
      </div>
    </section>
  </main>
</template>
