import uuid
import hashlib
import time as time_module
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import verify_password, hash_password, create_access_token, decode_access_token
from app.models import Customer, ApiKey, Model, Provider, UsageLog
from app.services.router import select_best_provider, call_provider
from app.schemas import (
    RegisterRequest, LoginRequest, TokenResponse, CustomerInfo,
    CreateApiKeyRequest, ApiKeyResponse,
    ChatCompletionRequest, ChatCompletionResponse,
    UsageInfo, ChatCompletionChoice, ChatMessageResponse,
)

router = APIRouter()


# ─── 认证依赖 ────────────────────────────────────────────

async def get_current_customer(
    authorization: str = Header(None),
    db: AsyncSession = Depends(get_db),
) -> Customer:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="缺少Authorization头")
    token = authorization[7:]
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="无效token")
    customer_id = int(payload["sub"])
    result = await db.execute(select(Customer).where(Customer.id == customer_id))
    customer = result.scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=401, detail="客户不存在")
    return customer


async def get_api_key_record(
    x_api_key: str = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
):
    if not x_api_key:
        raise HTTPException(status_code=401, detail="缺少X-API-Key")
    key_hash = hashlib.sha256(x_api_key.encode()).hexdigest()
    result = await db.execute(
        select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_active == True)
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=401, detail="无效或已禁用的API Key")

    record.last_used_at = datetime.utcnow()
    await db.commit()

    c_result = await db.execute(select(Customer).where(Customer.id == record.customer_id))
    customer = c_result.scalar_one_or_none()
    if not customer or customer.status != "active":
        raise HTTPException(status_code=403, detail="账户已被禁用")
    return record, customer


# ─── 客户管理 ─────────────────────────────────────────────

@router.post("/auth/register", response_model=TokenResponse)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(Customer).where(Customer.email == req.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="该邮箱已注册")
    customer = Customer(
        name=req.name,
        email=req.email,
        password_hash=hash_password(req.password),
        balance=0.0,
    )
    db.add(customer)
    await db.commit()
    await db.refresh(customer)
    token = create_access_token({"sub": customer.id})
    return TokenResponse(access_token=token)


@router.post("/auth/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Customer).where(Customer.email == req.email))
    customer = result.scalar_one_or_none()
    if not customer or not verify_password(req.password, customer.password_hash):
        raise HTTPException(status_code=401, detail="邮箱或密码错误")
    token = create_access_token({"sub": customer.id})
    return TokenResponse(access_token=token)


@router.get("/customers/me", response_model=CustomerInfo)
async def get_me(customer: Customer = Depends(get_current_customer)):
    return CustomerInfo(
        id=customer.id,
        name=customer.name,
        email=customer.email,
        tier=customer.tier.value,
        balance=customer.balance,
        status=customer.status.value,
    )


@router.put("/customers/me/balance")
async def update_balance(
    amount: float,
    customer: Customer = Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    """充值（仅演示用，生产应接入支付）"""
    if amount == 0:
        raise HTTPException(status_code=400, detail="金额不能为0")
    customer.balance += amount
    await db.commit()
    return {"balance": round(customer.balance, 4)}


# ─── API Key管理 ──────────────────────────────────────────

@router.post("/api-keys", response_model=ApiKeyResponse)
async def create_api_key(
    req: CreateApiKeyRequest,
    customer: Customer = Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    raw_key = f"sk-inf-{uuid.uuid4().hex}{uuid.uuid4().hex[:16]}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    record = ApiKey(customer_id=customer.id, key_hash=key_hash, name=req.name)
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return ApiKeyResponse(
        id=record.id,
        name=record.name,
        key=raw_key,
        daily_quota=record.daily_quota,
        total_quota=record.total_quota,
        used_quota=record.used_quota,
        is_active=record.is_active,
        created_at=record.created_at.isoformat(),
    )


@router.get("/api-keys")
async def list_api_keys(
    customer: Customer = Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ApiKey).where(ApiKey.customer_id == customer.id))
    keys = result.scalars().all()
    return [
        {
            "id": k.id, "name": k.name,
            "daily_quota": k.daily_quota,
            "total_quota": k.total_quota,
            "used_quota": k.used_quota,
            "is_active": k.is_active,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            "created_at": k.created_at.isoformat(),
        }
        for k in keys
    ]


@router.delete("/api-keys/{key_id}")
async def delete_api_key(
    key_id: int,
    customer: Customer = Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.customer_id == customer.id)
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail="API Key不存在")
    record.is_active = False
    await db.commit()
    return {"message": "API Key已禁用"}


# ─── OpenAI兼容 chat completions ──────────────────────────

@router.post("/v1/chat/completions")
async def chat_completions(
    request: ChatCompletionRequest,
    api_key_record=Depends(get_api_key_record),
    db: AsyncSession = Depends(get_db),
):
    api_key_record, customer = api_key_record
    request_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"

    # 1. 查模型配置
    model_result = await db.execute(
        select(Model).where(Model.name == request.model, Model.enabled == True)
    )
    model_cfg = model_result.scalar_one_or_none()
    if not model_cfg:
        raise HTTPException(status_code=404, detail=f"模型 {request.model} 不存在")

    # 2. 预扣费检查（余额不足则拒绝）
    estimated_cost = (model_cfg.input_price * 500 + model_cfg.output_price * 300) / 1000
    if customer.balance < -estimated_cost:
        raise HTTPException(status_code=402, detail="余额不足")

    # 3. 选provider
    provider = await select_best_provider(request.model)
    if not provider:
        raise HTTPException(status_code=503, detail="当前无可用算力节点")

    # 4. 调用provider
    t0 = time_module.time()
    try:
        result = await call_provider(
            provider,
            request.model,
            [m.model_dump() for m in request.messages],
            stream=request.stream,
            temperature=request.temperature,
            top_p=request.top_p,
            max_tokens=request.max_tokens,
            stop=request.stop,
            seed=request.seed,
        )
        latency_ms = int((time_module.time() - t0) * 1000)
    except Exception as e:
        # 记录失败日志
        log = UsageLog(
            api_key_id=api_key_record.id,
            customer_id=customer.id,
            model_id=model_cfg.id,
            provider_id=provider.id,
            latency_ms=int((time_module.time() - t0) * 1000),
            is_success=False,
            error_message=str(e)[:500],
            request_id=request_id,
        )
        db.add(log)
        await db.commit()
        raise HTTPException(status_code=502, detail=f"上游调用失败: {str(e)}")

    input_tokens = result["input_tokens"]
    output_tokens = result["output_tokens"]
    cached_tokens = result["cached_tokens"]
    provider_latency = result["provider_latency_ms"]
    data = result["data"]

    # 5. 计算实际费用
    actual_cost = (
        model_cfg.input_price * input_tokens +
        model_cfg.output_price * output_tokens
    ) / 1000
    customer.balance -= actual_cost
    api_key_record.used_quota += input_tokens + output_tokens

    # 6. 记录日志
    log = UsageLog(
        api_key_id=api_key_record.id,
        customer_id=customer.id,
        model_id=model_cfg.id,
        provider_id=provider.id,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
        input_cost=model_cfg.input_price * input_tokens / 1000,
        output_cost=model_cfg.output_price * output_tokens / 1000,
        total_cost=actual_cost,
        latency_ms=latency_ms,
        provider_latency_ms=provider_latency,
        is_success=True,
        request_id=request_id,
    )
    db.add(log)
    await db.commit()

    # 7. 返回OpenAI兼容响应
    content = ""
    if "choices" in data and len(data["choices"]) > 0:
        content = data["choices"][0]["message"]["content"] or ""

    return ChatCompletionResponse(
        id=request_id,
        created=int(time_module.time()),
        model=request.model,
        choices=[
            ChatCompletionChoice(
                index=0,
                message=ChatMessageResponse(content=content),
                finish_reason=data.get("choices", [{}])[0].get("finish_reason") if "choices" in data else None,
            )
        ],
        usage=UsageInfo(
            prompt_tokens=input_tokens,
            completion_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
        ),
    )


# ─── 模型列表 ─────────────────────────────────────────────

@router.get("/v1/models")
async def list_models(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Model).where(Model.enabled == True))
    models = result.scalars().all()
    return {
        "object": "list",
        "data": [
            {
                "id": m.name,
                "object": "model",
                "created": int(m.created_at.timestamp()),
                "owned_by": "platform",
                "permission": [],
            }
            for m in models
        ],
    }


# ─── 用量查询 ─────────────────────────────────────────────

@router.get("/usage/summary")
async def get_usage_summary(
    customer: Customer = Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    since = datetime.utcnow() - timedelta(days=7)
    result = await db.execute(
        select(
            func.sum(UsageLog.input_tokens).label("total_input"),
            func.sum(UsageLog.output_tokens).label("total_output"),
            func.sum(UsageLog.total_cost).label("total_cost"),
            func.count(UsageLog.id).label("total_calls"),
        ).where(
            and_(UsageLog.customer_id == customer.id, UsageLog.created_at >= since)
        )
    )
    row = result.one()
    return {
        "period": "最近7天",
        "total_input_tokens": row.total_input or 0,
        "total_output_tokens": row.total_output or 0,
        "total_cost": round(row.total_cost or 0, 4),
        "total_calls": row.total_calls or 0,
        "balance": round(customer.balance, 4),
    }


@router.get("/usage/logs")
async def get_usage_logs(
    limit: int = 20,
    offset: int = 0,
    customer: Customer = Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(UsageLog)
        .where(UsageLog.customer_id == customer.id)
        .order_by(UsageLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    logs = result.scalars().all()
    return [
        {
            "request_id": log.request_id,
            "model_id": log.model_id,
            "provider_id": log.provider_id,
            "input_tokens": log.input_tokens,
            "output_tokens": log.output_tokens,
            "total_cost": round(log.total_cost, 6),
            "latency_ms": log.latency_ms,
            "is_success": log.is_success,
            "error_message": log.error_message,
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]


# ─── 管理后台 API（平台方自己用）───────────────────────────

@router.get("/admin/providers")
async def admin_list_providers(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Provider).order_by(Provider.priority))
    providers = result.scalars().all()
    return [
        {
            "id": p.id, "name": p.name, "type": p.type.value,
            "endpoint": p.endpoint, "base_cost": p.base_cost,
            "priority": p.priority, "status": p.status.value,
            "is_shadow": p.is_shadow, "max_qps": p.max_qps,
            "success_rate": round(p.success_rate, 4),
            "avg_latency_ms": round(p.avg_latency_ms, 1),
            "created_at": p.created_at.isoformat(),
        }
        for p in providers
    ]


@router.post("/admin/providers")
async def admin_create_provider(
    name: str, type_: str, endpoint: str,
    api_key: str | None = None, base_cost: float = 0.0, priority: int = 100,
    db: AsyncSession = Depends(get_db),
):
    from app.models import ProviderType
    provider = Provider(
        name=name,
        type=ProviderType(type_),
        endpoint=endpoint,
        api_key=api_key,
        base_cost=base_cost,
        priority=priority,
    )
    db.add(provider)
    await db.commit()
    await db.refresh(provider)
    return {"id": provider.id, "name": provider.name}


@router.put("/admin/providers/{provider_id}/status")
async def admin_update_provider_status(
    provider_id: int, status: str, db: AsyncSession = Depends(get_db),
):
    from app.models import ProviderStatus
    result = await db.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider不存在")
    provider.status = ProviderStatus(status)
    await db.commit()
    return {"message": "状态已更新"}


@router.get("/admin/customers")
async def admin_list_customers(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Customer).order_by(Customer.created_at.desc()))
    customers = result.scalars().all()
    return [
        {
            "id": c.id, "name": c.name, "email": c.email,
            "tier": c.tier.value, "balance": round(c.balance, 4),
            "status": c.status.value, "created_at": c.created_at.isoformat(),
        }
        for c in customers
    ]


@router.get("/admin/models")
async def admin_list_all_models(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Model))
    models = result.scalars().all()
    return [
        {
            "id": m.id, "provider_id": m.provider_id,
            "name": m.name, "display_name": m.display_name,
            "input_price": m.input_price, "output_price": m.output_price,
            "cost_input": m.cost_input, "cost_output": m.cost_output,
            "enabled": m.enabled, "created_at": m.created_at.isoformat(),
        }
        for m in models
    ]
