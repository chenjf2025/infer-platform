import httpx
import time
from sqlalchemy import select, asc

from app.models import Provider, Model
from app.core.database import AsyncSessionLocal


async def select_best_provider(model_name: str, strategy: str = "cost") -> Provider | None:
    """
    根据策略选择最优provider。
    strategy: cost / latency / mixed
    必须筛选有有效 api_key 的 provider。
    """
    async with AsyncSessionLocal() as db:
        base_filters = [
            Model.name == model_name,
            Model.enabled == True,
            Provider.status == "active",
            Provider.is_shadow == False,
            Provider.api_key != None,
            Provider.api_key != "",
        ]

        if strategy == "cost":
            stmt = (
                select(Provider)
                .join(Model, Provider.id == Model.provider_id)
                .where(*base_filters)
                .order_by(Provider.base_cost.asc())
                .limit(1)
            )
        elif strategy == "latency":
            stmt = (
                select(Provider)
                .join(Model, Provider.id == Model.provider_id)
                .where(*base_filters)
                .order_by(Provider.avg_latency_ms.asc())
                .limit(1)
            )
        else:
            # mixed: 权重综合评分
            stmt = (
                select(Provider)
                .join(Model, Provider.id == Model.provider_id)
                .where(*base_filters)
            )
            result = await db.execute(stmt)
            providers = result.scalars().all()
            if not providers:
                return None
            scored = [(p, p.base_cost * 0.4 + p.avg_latency_ms * 0.6) for p in providers]
            return min(scored, key=lambda x: x[1])[0]

        result = await db.execute(stmt)
        return result.scalar_one_or_none()


async def call_provider(provider: Provider, model_name: str, messages: list,
                        stream: bool = False, **kwargs) -> dict:
    """调用provider的OpenAI兼容API"""
    headers = {"Authorization": f"Bearer {provider.api_key}", "Content-Type": "application/json"}
    payload = {"model": model_name, "messages": messages, "stream": stream}
    for k, v in kwargs.items():
        if v is not None:
            payload[k] = v

    async with httpx.AsyncClient(timeout=120.0) as client:
        t0 = time.time()
        try:
            resp = await client.post(
                f"{provider.endpoint}/v1/chat/completions",
                headers=headers,
                json=payload,
            )
        except httpx.RequestError as e:
            raise Exception(f"连接Provider失败: {e}")
        provider_latency = int((time.time() - t0) * 1000)

        if resp.status_code != 200:
            raise Exception(f"Provider返回错误 {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        usage = data.get("usage", {})
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)
        cached_tokens = usage.get("cached_tokens", 0)

        return {
            "data": data,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cached_tokens": cached_tokens,
            "provider_latency_ms": provider_latency,
        }
