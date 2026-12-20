/**
 * 资产表格标签/术语行内编辑列通用接线（连接库服务链统一列项）：
 * cell(row, kind) 渲染 TagsInlineCell 并接管行级保存状态；保存默认走
 * patchEntityByName(collection, fqn)（JSON Patch add 整体替换 tags），
 * 列/服务等特殊端点经 saveTags 覆盖；成功后统一 toast + refresh。
 */
import { h, ref } from "vue";
import { toast } from "vue-sonner";

import type { SettingsTagLabel, TagLabel } from "@/ontology/api/om";
import { patchEntityByName } from "@/ontology/api/shared/entityEngine";
import TagsInlineCell from "./TagsInlineCell.vue";

export type InlineTagsCellKind = "tags" | "glossary";

export interface InlineTagsCellRow {
  deleted?: boolean;
  fullyQualifiedName?: string;
  id?: string;
  name: string;
  tags?: SettingsTagLabel[];
}

export interface UseInlineTagsCellOptions {
  /** patchEntityByName 的 collection（缺省 saveTags 时必填） */
  collection?: string;
  /** 按通道判定写权限（标签/术语权限码可不同）；不传则只读 */
  canEdit?: (kind: InlineTagsCellKind) => boolean;
  /** 保存成功后的行数据刷新（通常为表格 refresh） */
  refresh: () => unknown;
  /** 自定义保存通道（列 patchColumn PUT 平铺 / 服务 patchService 等特殊端点） */
  saveTags?: (
    row: InlineTagsCellRow,
    kind: InlineTagsCellKind,
    nextTags: TagLabel[]
  ) => Promise<unknown>;
}

export function useInlineTagsCell(options: UseInlineTagsCellOptions) {
  const savingCellKey = ref("");

  function rowKey(row: InlineTagsCellRow) {
    return row.id || row.fullyQualifiedName || row.name;
  }

  /** 表格列 cell 渲染入口：cell(row.original, "tags" | "glossary") */
  function cell(row: InlineTagsCellRow, kind: InlineTagsCellKind) {
    const key = `${rowKey(row)}:${kind}`;
    return h(TagsInlineCell, {
      canEdit: !row.deleted && (options.canEdit?.(kind) ?? false),
      kind,
      saving: savingCellKey.value === key,
      tags: row.tags,
      onSave: (nextTags: TagLabel[]) => void save(row, kind, nextTags),
    });
  }

  async function save(row: InlineTagsCellRow, kind: InlineTagsCellKind, nextTags: TagLabel[]) {
    const key = `${rowKey(row)}:${kind}`;
    savingCellKey.value = key;
    try {
      if (options.saveTags) {
        await options.saveTags(row, kind, nextTags);
      } else {
        const fqn = row.fullyQualifiedName || row.name;
        if (!fqn) {
          throw new Error("实体缺少 fullyQualifiedName，无法保存");
        }
        if (!options.collection) {
          throw new Error("缺少 PATCH 通道 collection");
        }
        await patchEntityByName(options.collection, fqn, [
          { op: "add", path: "/tags", value: nextTags },
        ]);
      }
      toast.success(kind === "tags" ? "标签已保存" : "术语已保存");
      await options.refresh();
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : kind === "tags" ? "标签保存失败" : "术语保存失败"
      );
    } finally {
      if (savingCellKey.value === key) {
        savingCellKey.value = "";
      }
    }
  }

  return { cell, savingCellKey };
}
