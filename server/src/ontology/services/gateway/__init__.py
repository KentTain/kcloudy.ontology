"""ontology 服务共用化网关面（对外统一编排入口）

消费方（ai 工具面 / inner 共享面 / PAT 写面）不再直调领域服务，
统一经本包网关：身份投影、应用上下文、写权限门与业务审计单点收口。

- tool_gateway：ai 工具面 20 读 + 10 写编排（蓝本 ai ontology_tools.py）
- provision_gateway：供应面原语（hr/metadata_ingestion 资产投放）
- ingestion_gateway：采集面原语（管线扫描/触发/运行记录）
"""
