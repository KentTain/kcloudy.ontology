<script lang="ts" setup>
import { Skeleton } from "@/components/ui/skeleton";
</script>

<template>
  <div class="min-h-0 flex-1 overflow-y-auto bg-background px-4 md:px-5">
    <section class="bg-card">
      <div class="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div class="min-w-0">
          <div class="flex items-center gap-3">
            <Skeleton class="size-10 shrink-0 rounded-md" />
            <div class="min-w-0 space-y-2">
              <Skeleton class="h-6 w-56 max-w-full" />
              <Skeleton class="h-4 w-80 max-w-full" />
            </div>
          </div>

          <div class="mt-3 flex flex-wrap items-center gap-2">
            <Skeleton class="h-6 w-24 rounded-lg" />
            <Skeleton class="h-6 w-20 rounded-lg" />
            <Skeleton class="h-6 w-20 rounded-lg" />
            <Skeleton class="h-6 w-24 rounded-lg" />
            <Skeleton class="h-6 w-20 rounded-lg" />
          </div>

          <Skeleton class="mt-3 h-4 w-full max-w-4xl" />
        </div>

        <div class="flex shrink-0 flex-wrap items-center gap-2">
          <Skeleton class="h-9 w-20 rounded-md" />
          <Skeleton class="h-9 w-20 rounded-md" />
          <Skeleton class="h-9 w-20 rounded-md" />
          <Skeleton class="h-9 w-20 rounded-md" />
        </div>
      </div>
    </section>

    <div class="mt-4 flex flex-col">
      <div class="inline-flex h-9 min-w-60 w-fit items-center justify-start gap-1 rounded-lg bg-muted p-1">
        <Skeleton class="h-7 w-16 rounded-md" />
        <Skeleton class="h-7 w-20 rounded-md" />
        <Skeleton class="h-7 w-20 rounded-md" />
      </div>

      <div class="mt-4 grid gap-4 bg-background rounded-md border p-4">
        <section class="grid gap-3">
          <div class="space-y-2">
            <Skeleton class="h-5 w-20" />
            <Skeleton class="h-4 w-80 max-w-full" />
          </div>
          <div class="flex flex-wrap gap-2">
            <Skeleton class="h-6 w-20 rounded-md" />
            <Skeleton class="h-6 w-24 rounded-md" />
          </div>
        </section>

        <section class="grid gap-3" v-for="section in 2" :key="section">
          <div class="space-y-2">
            <Skeleton class="h-5 w-24" />
            <Skeleton class="h-4 w-72 max-w-full" />
          </div>
          <div class="grid gap-3">
            <Skeleton class="h-16 rounded-md" />
            <Skeleton class="h-16 rounded-md" />
          </div>
        </section>
      </div>
    </div>
  </div>
</template>
