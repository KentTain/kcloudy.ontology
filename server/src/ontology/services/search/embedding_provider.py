"""嵌入向量提供方（跨模块经 ai inner 接口，禁止直接导入 ai）"""

from typing import Protocol

import httpx

from framework.configs import get_settings
from framework.tenant.context import TenantContext


class EmbeddingProvider(Protocol):
    """向量提供方协议：文本列表 -> 向量列表"""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        ...


class AiInnerEmbeddingProvider:
    """默认实现：调 ai 模块 inner 嵌入接口"""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        settings = get_settings()
        # 未配置时推导平台自身地址（历史兜底硬编码 8000 与默认端口不符，恒 502）
        base = settings.ontology.embedding_base_url or (
            f"http://127.0.0.1:{settings.server.port}"
        )
        # inner 端点 body 契约 {tenant_id, texts}（对齐 document segment_generator_client）
        tenant_id = TenantContext.get_tenant_id()
        if not tenant_id:
            raise ValueError("嵌入调用缺少租户上下文")
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{base}/ai/inner/v1/embeddings",
                json={"tenant_id": tenant_id, "texts": texts},
            )
            response.raise_for_status()
            # 响应为 ApiResponse 信封：data.vectors（model 为空=未配向量模型，返回空列表）
            return response.json()["data"]["vectors"]


_provider: EmbeddingProvider | None = None


def get_embedding_provider() -> EmbeddingProvider:
    """当前向量提供方（测试可注入替身）"""
    global _provider
    if _provider is None:
        _provider = AiInnerEmbeddingProvider()
    return _provider


def set_embedding_provider(provider: EmbeddingProvider | None) -> None:
    """注入/重置向量提供方"""
    global _provider
    _provider = provider
