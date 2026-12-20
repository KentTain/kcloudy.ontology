/**
 * 导入留档状态机（缺口④：模型导入资产登记处）
 *
 * 本地文件选择即旁路上传 document 临时区（不阻塞既有导入预检——预检仍用
 * 本地读文本），正式导入成功后 move_temp_files 转正个人文档库完成资产
 * 登记；上传/转正失败或导入失败/取消均静默降级，留 temp 由每日清理兜底。
 * 上传一步经 usePlatformUpload 统一消费姿势（common/upload 共享底座）。
 */

import { ref } from "vue";

import { usePlatformUpload } from "@/components/common/upload";
import { list_libraries } from "@/document/api/library/library";
import { move_temp_files } from "@/document/api/library/temp";

export function useImportArchive() {
  /** 临时区 file_id（空 = 无留档在途） */
  const archiveFileId = ref("");
  const { uploading: archiving, upload } = usePlatformUpload();

  /** 本地文件旁路上传临时区：失败静默（留档是旁路能力，不阻塞导入） */
  async function archiveLocalFile(file: File): Promise<void> {
    const result = await upload(file);
    archiveFileId.value = result?.id ?? "";
  }

  /** 导入成功后转正个人文档库（无留档/无个人库/失败均静默返回 false） */
  async function commitArchive(): Promise<boolean> {
    const fileId = archiveFileId.value;
    if (!fileId) return false;
    archiveFileId.value = "";
    try {
      const response = await list_libraries({ page: 1, page_size: 100 });
      const personal = (response.data ?? []).find((library) => library.type === "personal");
      if (!personal) return false;
      await move_temp_files({ file_ids: [fileId], target_library_id: personal.id });
      return true;
    } catch {
      return false;
    }
  }

  /** 清除在途留档（弹窗重开/切换来源到文档库时） */
  function resetArchive(): void {
    archiveFileId.value = "";
  }

  return { archiveFileId, archiving, archiveLocalFile, commitArchive, resetArchive };
}
