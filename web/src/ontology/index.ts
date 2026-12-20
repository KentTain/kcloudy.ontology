/**
 * ontology 模块入口（OpenMetadata 全量复刻域）
 */

import type { ModuleDescriptor } from "@/framework/module/types";
import { ontologyRoutes } from "./router";

export const ontologyModule: ModuleDescriptor = {
  name: "ontology",
  version: "0.1.0",
  getRoutes: () => ontologyRoutes,
  icon: "network",
};

export default ontologyModule;
