import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

/**
 * vendor 收口守卫（2026-10 收口后）：
 * 原 D5 隔离（模块内 vendor）已演进为统一组件库 @/components。
 * 1) ontology 源码零 vendor 反向引用；2) 静态资源迁移完整性断言原样保留。
 */

function collectSources(dir: string): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) out.push(...collectSources(full));
    else if (/\.(vue|ts)$/.test(entry)) out.push(readFileSync(full, "utf8"));
  }
  return out;
}

describe("ontology vendor 收口守卫", () => {
  it("ontology 源码零 vendor 引用（收口完成态）", () => {
    const ontologyDir = join(import.meta.dirname, "../../../../src/ontology");
    const offenders = collectSources(ontologyDir).filter((text) =>
      /ontology[/\\]vendor/.test(text)
    );
    expect(offenders).toEqual([]);
  });

  it("静态资源迁移完整：entity/service 图标经 glob 可枚举", () => {
    const serviceIcons = import.meta.glob("@/ontology/assets/service/*.{png,svg}");
    const servicePrefixed = import.meta.glob("@/ontology/assets/service/service-icon-*.{png,svg}");
    const entityIcons = import.meta.glob("@/ontology/assets/entity/*.{png,svg}");
    // 源侧 service 103（89 件 service-icon-* + 14 件别名映射杂名）/ entity 26
    expect(Object.keys(serviceIcons).length).toBe(103);
    expect(Object.keys(servicePrefixed).length).toBe(89);
    expect(Object.keys(entityIcons).length).toBeGreaterThanOrEqual(20);
  });
});
