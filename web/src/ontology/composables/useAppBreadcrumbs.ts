import {
  type ComputedRef,
  computed,
  type InjectionKey,
  inject,
  type MaybeRefOrGetter,
  onBeforeUnmount,
  provide,
  ref,
  toValue,
  watchEffect,
} from "vue";

export interface AppBreadcrumbItem {
  label: string;
  to?: string;
}

interface AppBreadcrumbContext {
  breadcrumbs: ComputedRef<AppBreadcrumbItem[]>;
  clearBreadcrumbs: () => void;
  setBreadcrumbs: (items: AppBreadcrumbItem[]) => void;
}

const APP_BREADCRUMB_KEY: InjectionKey<AppBreadcrumbContext> = Symbol("app-breadcrumb");

export function provideAppBreadcrumbs() {
  const items = ref<AppBreadcrumbItem[]>([]);

  function setBreadcrumbs(nextItems: AppBreadcrumbItem[]) {
    items.value = nextItems.filter((item) => item.label.trim());
  }

  function clearBreadcrumbs() {
    items.value = [];
  }

  const context: AppBreadcrumbContext = {
    breadcrumbs: computed(() => items.value),
    clearBreadcrumbs,
    setBreadcrumbs,
  };

  provide(APP_BREADCRUMB_KEY, context);

  return context;
}

export function useAppBreadcrumbs(items: MaybeRefOrGetter<AppBreadcrumbItem[]>) {
  const context = inject(APP_BREADCRUMB_KEY, undefined);

  if (!context) {
    return;
  }

  watchEffect(() => {
    context.setBreadcrumbs(toValue(items));
  });

  onBeforeUnmount(() => {
    context.clearBreadcrumbs();
  });
}
