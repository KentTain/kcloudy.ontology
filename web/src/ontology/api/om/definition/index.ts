import { access } from "./access";
import { alerts } from "./alerts";
import { announcement } from "./announcement";
import { categories } from "./categories";
import { dataInsights } from "./data-insights";
import { dataProduct } from "./data-product";
import { dataQuality } from "./data-quality";
import { database } from "./database";
import { domain } from "./domain";
import { explore } from "./explore";
import { feed } from "./feed";
import { glossary } from "./glossary";
import { incidentManager } from "./incident-manager";
import { kpi } from "./kpi";
import { lineage } from "./lineage";
import { members } from "./members";
import { metrics } from "./metrics";
import { myData } from "./my-data";
import { ontology } from "./ontology";
import { pipeline } from "./pipeline";
import { query } from "./query";
import { search } from "./search";
import { settings } from "./settings";
import { settingsCustomProperties } from "./settings-custom-properties";
import { settingsServices } from "./settings-services";
import { system } from "./system";
import { table } from "./table";
import { testLibrary } from "./test-library";
import { topic } from "./topic";

export { GLOSSARY_TERM_DETAIL_FIELDS } from "./glossary";

/** Metadata（OM 契约）28 个业务域 API 定义（members 为 iam 桥接投影；排除域未迁：users/bots/apps/auth）。 */
export const definition = {
  access,
  announcement,
  alerts,
  categories,
  dataInsights,
  dataQuality,
  dataProduct,
  database,
  domain,
  explore,
  feed,
  glossary,
  incidentManager,
  kpi,
  lineage,
  members,
  metrics,
  myData,
  ontology,
  pipeline,
  query,
  settings,
  settingsCustomProperties,
  search,
  settingsServices,
  system,
  table,
  testLibrary,
  topic,
};
