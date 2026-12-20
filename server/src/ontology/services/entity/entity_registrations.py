"""ontology 实体内核进程级登记（module.py 顶层调用，Web/Listener/Task 三进程一致）

能力提供者（csv/social/custom_property/hard_delete）、全局 PATCH 守卫
（ODCS 契约管理只读）与写路径观察者（嵌入/图谱投影/活动信息流）统一
在此登记。幂等：测试环境可重复调用（module.py 导入 + conftest 夹具）。
"""


def _guard_odcs_case_patchable(spec, entity, operations: list[dict]) -> None:
    """ODCS 契约管理的用例仅可经契约链路修改（载荷条件守卫，全实体生效）"""
    from ontology.services.contract.odcs_service import assert_odcs_case_patchable

    assert_odcs_case_patchable(entity.payload)


def register_ontology_entity_registrations() -> None:
    """登记能力提供者、全局守卫与写路径观察者（幂等）"""
    from framework.entity import observers as entity_observers
    from framework.entity.capabilities import (
        GLOBAL_PATCH_GUARDS,
        get_capability_provider,
        register_capability_provider,
        register_global_patch_guard,
    )

    if get_capability_provider("csv") is None:
        from ontology.services.entity.csv_service import entity_csv_service

        register_capability_provider("csv", entity_csv_service)
    if get_capability_provider("social") is None:
        from ontology.services.entity.entity_social_service import entity_social_service

        register_capability_provider("social", entity_social_service)
    if get_capability_provider("custom_property") is None:
        from ontology.services.entity.custom_property_service import custom_property_service

        register_capability_provider("custom_property", custom_property_service)
    if get_capability_provider("hard_delete") is None:
        from ontology.services.entity import entity_hard_delete_service

        register_capability_provider("hard_delete", entity_hard_delete_service)
    if _guard_odcs_case_patchable not in GLOBAL_PATCH_GUARDS:
        register_global_patch_guard(_guard_odcs_case_patchable)

    from ontology.services.entity.entity_write_observers import (
        ENTITY_WRITE_OBSERVERS_ONTOLOGY,
    )

    for observer in ENTITY_WRITE_OBSERVERS_ONTOLOGY:
        if observer not in entity_observers.ENTITY_WRITE_OBSERVERS:
            entity_observers.ENTITY_WRITE_OBSERVERS.append(observer)
