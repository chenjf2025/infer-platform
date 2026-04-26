"""
初始化种子数据：添加Provider和Model
运行: python seed.py
"""
import asyncio, sys
sys.path.insert(0, ".")

from app.core.database import AsyncSessionLocal
from app.models import Provider, Model, ProviderType
from sqlalchemy import select


async def seed():
    async with AsyncSessionLocal() as db:
        for p_data in PROVIDERS:
            models_data = p_data.pop("models")
            existing = await db.execute(select(Provider).where(Provider.name == p_data["name"]))
            if existing.scalar_one_or_none():
                print(f"  Provider [{p_data['name']}] 已存在，跳过")
                continue

            provider = Provider(**p_data)
            db.add(provider)
            await db.flush()

            for m_data in models_data:
                model = Model(provider_id=provider.id, **m_data)
                db.add(model)

            print(f"  ✓ Provider [{p_data['name']}] + {len(models_data)}个模型")

        await db.commit()
    print("\n✅ 种子数据初始化完成！")


PROVIDERS = [
    {
        "name": "自营GPU集群",
        "type": ProviderType.SELF_HOSTED,
        "endpoint": "http://localhost:8001",
        "api_key": "",
        "base_cost": 0.0,
        "priority": 1,
        "models": [
            {"name": "qwen3.6", "display_name": "Qwen3.6", "input_price": 0.5, "output_price": 1.5, "cost_input": 0.0, "cost_output": 0.0},
            {"name": "deepseek-v4", "display_name": "DeepSeek V4", "input_price": 0.8, "output_price": 2.0, "cost_input": 0.0, "cost_output": 0.0},
            {"name": "llama3.3", "display_name": "LLaMA 3.3", "input_price": 0.6, "output_price": 1.8, "cost_input": 0.0, "cost_output": 0.0},
        ],
    },
    {
        "name": "DeepSeek官方",
        "type": ProviderType.THIRD_PARTY,
        "endpoint": "https://api.deepseek.com",
        "api_key": "",
        "base_cost": 0.1,
        "priority": 2,
        "models": [
            {"name": "deepseek-chat", "display_name": "DeepSeek V3", "input_price": 1.0, "output_price": 2.0, "cost_input": 0.1, "cost_output": 0.1},
            {"name": "deepseek-reasoner", "display_name": "DeepSeek R1", "input_price": 4.0, "output_price": 16.0, "cost_input": 0.1, "cost_output": 0.4},
        ],
    },
    {
        "name": "MiniMax",
        "type": ProviderType.THIRD_PARTY,
        "endpoint": "https://api.minimax.chat/v",
        "api_key": "",
        "base_cost": 0.2,
        "priority": 3,
        "models": [
            {"name": "MiniMax-Text-01", "display_name": "MiniMax Text", "input_price": 1.2, "output_price": 2.4, "cost_input": 0.2, "cost_output": 0.2},
        ],
    },
]


if __name__ == "__main__":
    asyncio.run(seed())
