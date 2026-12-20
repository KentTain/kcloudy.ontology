/**
 * 导入留档状态机单元测试（缺口④）：本地文件旁路上传临时区、导入成功后
 * 转正个人文档库（temp 库排除）、失败静默降级不阻塞导入。
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

const uploadFile = vi.fn();
const listLibraries = vi.fn();
const moveTempFiles = vi.fn();

vi.mock("@/document/api/library/upload", () => ({
  upload_file: (...args: unknown[]) => uploadFile(...args),
}));
vi.mock("@/document/api/library/library", () => ({
  list_libraries: (...args: unknown[]) => listLibraries(...args),
}));
vi.mock("@/document/api/library/temp", () => ({
  move_temp_files: (...args: unknown[]) => moveTempFiles(...args),
}));

import { useImportArchive } from "@/ontology/composables/useImportArchive";

const LIBRARIES = [
  { id: "lib-team", name: "团队库", type: "team" },
  { id: "lib-temp", name: "临时库", type: "temp" },
  { id: "lib-personal", name: "我的个人文档库", type: "personal" },
];

describe("useImportArchive", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("留档链：文件上传临时区 → 转正个人文档库（temp 库排除）", async () => {
    uploadFile.mockResolvedValue({ id: "f-1", name: "terms.csv" });
    listLibraries.mockResolvedValue({ data: LIBRARIES });
    moveTempFiles.mockResolvedValue([]);
    const { archiveFileId, archiveLocalFile, commitArchive } = useImportArchive();

    await archiveLocalFile(new File(["a"], "terms.csv", { type: "text/csv" }));
    expect(uploadFile).toHaveBeenCalledTimes(1);
    expect(archiveFileId.value).toBe("f-1");

    const moved = await commitArchive();
    expect(moved).toBe(true);
    expect(listLibraries).toHaveBeenCalledWith({ page: 1, page_size: 100 });
    expect(moveTempFiles).toHaveBeenCalledWith({
      file_ids: ["f-1"],
      target_library_id: "lib-personal",
    });
    // 转正后清空在途留档（重复 commit 幂等空转）
    expect(await commitArchive()).toBe(false);
    expect(moveTempFiles).toHaveBeenCalledTimes(1);
  });

  it("上传失败静默降级：无留档在途，commit 空转不触达文档库", async () => {
    uploadFile.mockRejectedValue(new Error("网络错误"));
    const { archiveFileId, archiveLocalFile, commitArchive } = useImportArchive();

    await archiveLocalFile(new File(["a"], "terms.csv"));
    expect(archiveFileId.value).toBe("");

    expect(await commitArchive()).toBe(false);
    expect(listLibraries).not.toHaveBeenCalled();
    expect(moveTempFiles).not.toHaveBeenCalled();
  });

  it("无个人文档库时不转正（静默返回 false）", async () => {
    uploadFile.mockResolvedValue({ id: "f-1" });
    listLibraries.mockResolvedValue({ data: [{ id: "lib-team", type: "team" }] });
    const { archiveLocalFile, commitArchive } = useImportArchive();

    await archiveLocalFile(new File(["a"], "terms.csv"));
    expect(await commitArchive()).toBe(false);
    expect(moveTempFiles).not.toHaveBeenCalled();
  });

  it("转正失败静默返回 false（temp 由每日清理兜底）", async () => {
    uploadFile.mockResolvedValue({ id: "f-1" });
    listLibraries.mockResolvedValue({ data: LIBRARIES });
    moveTempFiles.mockRejectedValue(new Error("move 失败"));
    const { archiveLocalFile, commitArchive } = useImportArchive();

    await archiveLocalFile(new File(["a"], "terms.csv"));
    await expect(commitArchive()).resolves.toBe(false);
  });
});
