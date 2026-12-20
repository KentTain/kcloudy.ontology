"""系统端点（OM /system 契约：client 构造期健康探测）"""

from fastapi import APIRouter
from fastapi.responses import ORJSONResponse

router = APIRouter()


@router.get("/system/version", response_class=ORJSONResponse)
async def system_version():
    """版本与修订（OM client OpenMetadata() 构造期会拉取本端点）"""
    return {"version": "2.0.2-ontology", "revision": "kcloudy-ontology-1.0"}
