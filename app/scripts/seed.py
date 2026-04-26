"""
初始化种子数据：添加Provider和Model

运行方式：python -m app.scripts.seed
"""
import asyncio
from app.core.database import AsyncSessionLocal, engine, Base
from app.models import Provider, Model, ProviderType


PROVIDERS = [
    # 自营GPU（vLLM）
    {
        "name": "自营GPU集群",
        "type": ProviderType.SELF_HOSTED,
        "endpoint": "http://localhost:8001",   # vLLM的OpenAI兼容API
        "api_key": "",                         # 内网无需key
        "base_cost": 0.0,                      # 自营算力成本最低
        "priority": 1,
        "models": [
            {"name": "qwen3.6", "display_name": "Qwen3.6", "input_price": 0.5, "output_price": 1.5, "cost_input": 0.0, "cost_output": 0.0},
            {"name": "deepseek-v4", "display_name": "DeepSeek V4", "input_price": 0.8, "output_price": 2.0, "cost_input": 0.0, "cost_output": 0.0},
            {"name": "llama3.3", "display_name": "LLaMA 3.3", "input_price": 0.6, "output_price": 1.8, "cost_input": 0.0, "cost_output": 0.0},
        ],
    },
    # DeepSeek官方
    {
        "name": "DeepSeek官方",
        "type": ProviderType.THIRD_PARTY,
        "endpoint": "https://api.deepseek.com",
        "api_key": "",  # 需要填入真实key
        "base_cost": 0.1,
        "priority": 2,
        "models": [
            {"name": "deepseek-chat", "display_name": "DeepSeek V3", "input_price": 1.0, "output_price": 2.0, "cost_input": 0.1, "cost_output": 0.1},
            {"name": "deepseek-reasoner", "display_name": "DeepSeek R1", "input_price": 4.0, "output_price": 16.0, "cost_input": 0.1, "cost_output": 0.4},
        ],
    },
    # MiniMax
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


async def seed():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        for p_data in PROVIDERS:
            models_data = p_data.pop("models")
            # 检查是否已存在
            from sqlalchemy import select
            existing = await db.execute(select(Provider).where(Provider.name == p_data["name"]))
            if existing.scalar_one_or_none():
                print(f"Provider {p_data['name']} 已存在，跳过")
                continue

            provider = Provider(**p_data)
            db.add(provider)
            await db.flush()

            for m_data in models_data:
                model = Model(provider_id=provider.id, **m_data)
                db.add(model)

            print(f"添加Provider: {p_data['name']} + {len(models_data)}个模型")

        await db.commit()
    print("种子数据初始化完成！")


if __name__ == "__main__":
    asyncio.run(seed())
