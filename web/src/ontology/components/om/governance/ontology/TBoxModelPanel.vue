<template>
  <div class="flex h-full min-h-0 flex-col gap-4 overflow-y-auto">
    <!-- 类 -->
    <section class="flex flex-col gap-2">
      <div class="flex items-center justify-between gap-2">
        <div>
          <h2 class="text-sm font-semibold">类</h2>
          <p class="text-xs text-muted-foreground">OWL Class，父类多选构成继承层级。</p>
        </div>
        <div class="flex items-center gap-2">
          <div class="relative w-48">
            <SearchIcon class="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              v-model="classSearch"
              class="h-8 pl-8"
              placeholder="搜索显示名"
              data-testid="tbox-class-search"
              @input="onClassSearchInput" />
          </div>
          <Button v-if="canWrite" size="sm" data-testid="tbox-class-create" @click="openClassCreate">
            <PlusIcon class="size-4" />
            新建类
          </Button>
        </div>
      </div>
      <div class="rounded-md border">
        <Table data-testid="tbox-class-table">
          <TableHeader>
            <TableRow>
              <TableHead class="w-40">显示名</TableHead>
              <TableHead class="w-40">名称</TableHead>
              <TableHead>父类</TableHead>
              <TableHead class="w-16 text-right">版本</TableHead>
              <TableHead v-if="canWrite" class="w-24 text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-if="classes.length === 0">
              <TableCell :colspan="canWrite ? 5 : 4" class="h-16 text-center text-muted-foreground">
                {{ classLoading ? "加载中..." : "暂无类，点击「新建类」开始建模" }}
              </TableCell>
            </TableRow>
            <TableRow v-for="item in classes" :key="item.id">
              <TableCell class="font-medium">{{ item.label }}</TableCell>
              <TableCell class="text-muted-foreground">{{ item.name }}</TableCell>
              <TableCell>
                <template v-if="item.parentClass.length">
                  <Badge v-for="parent in item.parentClass" :key="parent" variant="secondary" class="mr-1">
                    {{ displayRef(parent) }}
                  </Badge>
                </template>
                <span v-else class="text-muted-foreground">—</span>
              </TableCell>
              <TableCell class="text-right text-muted-foreground">v{{ item.version }}</TableCell>
              <TableCell v-if="canWrite" class="text-right">
                <Button variant="ghost" size="sm" @click="openClassEdit(item)">编辑</Button>
                <Button
                  variant="ghost"
                  size="sm"
                  class="text-destructive"
                  :disabled="operatingIds.has(item.id)"
                  @click="openClassDelete(item)">
                  删除
                </Button>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </section>

    <!-- 属性 -->
    <section class="flex flex-col gap-2">
      <div class="flex items-center justify-between gap-2">
        <div>
          <h2 class="text-sm font-semibold">属性</h2>
          <p class="text-xs text-muted-foreground">
            数据属性（DATATYPE）取值内置类型；对象属性（OBJECT）关联到类。
          </p>
        </div>
        <div class="flex items-center gap-2">
          <div class="relative w-48">
            <SearchIcon class="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              v-model="propertySearch"
              class="h-8 pl-8"
              placeholder="搜索显示名"
              data-testid="tbox-property-search"
              @input="onPropertySearchInput" />
          </div>
          <Button v-if="canWrite" size="sm" data-testid="tbox-property-create" @click="openPropertyCreate">
            <PlusIcon class="size-4" />
            新建属性
          </Button>
        </div>
      </div>
      <div class="rounded-md border">
        <Table data-testid="tbox-property-table">
          <TableHeader>
            <TableRow>
              <TableHead class="w-40">显示名</TableHead>
              <TableHead class="w-40">名称</TableHead>
              <TableHead class="w-24">类型</TableHead>
              <TableHead>定义域</TableHead>
              <TableHead>值域</TableHead>
              <TableHead class="w-16 text-right">版本</TableHead>
              <TableHead v-if="canWrite" class="w-24 text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-if="properties.length === 0">
              <TableCell :colspan="canWrite ? 7 : 6" class="h-16 text-center text-muted-foreground">
                {{ propertyLoading ? "加载中..." : "暂无属性，点击「新建属性」开始建模" }}
              </TableCell>
            </TableRow>
            <TableRow v-for="item in properties" :key="item.id">
              <TableCell class="font-medium">{{ item.label }}</TableCell>
              <TableCell class="text-muted-foreground">{{ item.name }}</TableCell>
              <TableCell>
                <Badge :variant="item.propertyType === 'OBJECT' ? 'default' : 'secondary'">
                  {{ item.propertyType }}
                </Badge>
              </TableCell>
              <TableCell>{{ displayRefs(item.domain) }}</TableCell>
              <TableCell>{{ displayRefs(item.range) }}</TableCell>
              <TableCell class="text-right text-muted-foreground">v{{ item.version }}</TableCell>
              <TableCell v-if="canWrite" class="text-right">
                <Button variant="ghost" size="sm" @click="openPropertyEdit(item)">编辑</Button>
                <Button
                  variant="ghost"
                  size="sm"
                  class="text-destructive"
                  :disabled="operatingIds.has(item.id)"
                  @click="openPropertyDelete(item)">
                  删除
                </Button>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </section>

    <WorkspaceClassFormDialog ref="classDialogRef" :class-options="allClasses" @saved="refreshAll" />
    <WorkspacePropertyFormDialog ref="propertyDialogRef" :class-options="allClasses" @saved="refreshAll" />
  </div>
</template>

<script lang="ts" setup>
import { PlusIcon, SearchIcon } from "lucide-vue-next";
import { computed, onMounted, ref, shallowRef } from "vue";
import { toast } from "vue-sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useUserStore } from "@/framework/stores";
import {
  deleteWorkspaceClass,
  deleteWorkspaceProperty,
  listWorkspaceClasses,
  listWorkspaceProperties,
  type WorkspaceClass,
  type WorkspaceProperty,
} from "@/ontology/api/governance/workspaceModel";
import WorkspaceClassFormDialog from "@/ontology/components/om/governance/ontology/WorkspaceClassFormDialog.vue";
import WorkspacePropertyFormDialog from "@/ontology/components/om/governance/ontology/WorkspacePropertyFormDialog.vue";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

defineOptions({ name: "TBoxModelPanel" });

const SEARCH_DEBOUNCE_MS = 300;

const userStore = useUserStore();
const messageBox = useMessageBox();
const canWrite = computed(() => userStore.hasPermission("ontology:model:write"));

const allClasses = ref<WorkspaceClass[]>([]);
const classes = ref<WorkspaceClass[]>([]);
const properties = ref<WorkspaceProperty[]>([]);
const classLoading = ref(false);
const propertyLoading = ref(false);
const classSearch = ref("");
const propertySearch = ref("");
const operatingIds = shallowRef(new Set<string>());
const classDialogRef = ref<InstanceType<typeof WorkspaceClassFormDialog>>();
const propertyDialogRef = ref<InstanceType<typeof WorkspacePropertyFormDialog>>();

let classSearchTimer: ReturnType<typeof setTimeout> | undefined;
let propertySearchTimer: ReturnType<typeof setTimeout> | undefined;

/** 引用展示：资源 id 优先映射已加载类显示名，外部 URI 原样 */
function displayRef(ref: string): string {
  const matched = allClasses.value.find((item) => item.id === ref);
  return matched ? matched.label : ref;
}

function displayRefs(refs: string[]): string {
  return refs.length ? refs.map(displayRef).join("、") : "—";
}

async function loadClasses() {
  classLoading.value = true;
  try {
    allClasses.value = await listWorkspaceClasses();
    classes.value = classSearch.value
      ? allClasses.value.filter((item) => item.label.includes(classSearch.value))
      : allClasses.value;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "类列表加载失败");
  } finally {
    classLoading.value = false;
  }
}

async function loadProperties() {
  propertyLoading.value = true;
  try {
    properties.value = await listWorkspaceProperties();
    if (propertySearch.value) {
      properties.value = properties.value.filter((item) =>
        item.label.includes(propertySearch.value)
      );
    }
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "属性列表加载失败");
  } finally {
    propertyLoading.value = false;
  }
}

function onClassSearchInput() {
  clearTimeout(classSearchTimer);
  classSearchTimer = setTimeout(() => void loadClasses(), SEARCH_DEBOUNCE_MS);
}

function onPropertySearchInput() {
  clearTimeout(propertySearchTimer);
  propertySearchTimer = setTimeout(() => void loadProperties(), SEARCH_DEBOUNCE_MS);
}

async function refreshAll() {
  await Promise.all([loadClasses(), loadProperties()]);
}

function openClassCreate() {
  classDialogRef.value?.openCreateDialog();
}

function openClassEdit(target: WorkspaceClass) {
  classDialogRef.value?.openEditDialog(target);
}

function openPropertyCreate() {
  propertyDialogRef.value?.openCreateDialog();
}

function openPropertyEdit(target: WorkspaceProperty) {
  propertyDialogRef.value?.openEditDialog(target);
}

function setOperating(id: string, operating: boolean) {
  const next = new Set(operatingIds.value);
  if (operating) {
    next.add(id);
  } else {
    next.delete(id);
  }
  operatingIds.value = next;
}

function openClassDelete(target: WorkspaceClass) {
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void removeClass(target).finally(done);
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确定删除类「${target.label}」吗？引用它的父类/域/范围边将一并移除。`,
    title: "确认删除",
    type: "warning",
  });
}

async function removeClass(target: WorkspaceClass) {
  setOperating(target.id, true);
  try {
    await deleteWorkspaceClass(target.id);
    toast.success("类已删除");
    await refreshAll();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除失败");
  } finally {
    setOperating(target.id, false);
  }
}

function openPropertyDelete(target: WorkspaceProperty) {
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void removeProperty(target).finally(done);
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确定删除属性「${target.label}」吗？`,
    title: "确认删除",
    type: "warning",
  });
}

async function removeProperty(target: WorkspaceProperty) {
  setOperating(target.id, true);
  try {
    await deleteWorkspaceProperty(target.id);
    toast.success("属性已删除");
    await refreshAll();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除失败");
  } finally {
    setOperating(target.id, false);
  }
}

onMounted(() => {
  void refreshAll();
});
</script>
