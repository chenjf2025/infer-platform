from datetime import datetime
from sqlalchemy import String, Float, Integer, DateTime, Boolean, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from app.core.database import Base


class ProviderType(str, enum.Enum):
    SELF_HOSTED = "self_hosted"
    THIRD_PARTY = "third_party"


class ProviderStatus(str, enum.Enum):
    ACTIVE = "active"
    DEGRADED = "degraded"
    DOWN = "down"


class Provider(Base):
    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    type: Mapped[ProviderType] = mapped_column(SAEnum(ProviderType))
    endpoint: Mapped[str] = mapped_column(String(500))
    api_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    base_cost: Mapped[float] = mapped_column(Float, default=0.0)
    priority: Mapped[int] = mapped_column(Integer, default=100)
    status: Mapped[ProviderStatus] = mapped_column(SAEnum(ProviderStatus), default=ProviderStatus.ACTIVE)
    is_shadow: Mapped[bool] = mapped_column(Boolean, default=False)
    max_qps: Mapped[int] = mapped_column(Integer, default=100)
    current_qps: Mapped[int] = mapped_column(Integer, default=0)
    success_rate: Mapped[float] = mapped_column(Float, default=1.0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 只定义子表关系，不定义反向
    models: Mapped[list["Model"]] = relationship("Model", back_populates="provider")


class Model(Base):
    __tablename__ = "models"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id"))
    name: Mapped[str] = mapped_column(String(100))
    display_name: Mapped[str] = mapped_column(String(100))
    input_price: Mapped[float] = mapped_column(Float, default=0.0)
    output_price: Mapped[float] = mapped_column(Float, default=0.0)
    cost_input: Mapped[float] = mapped_column(Float, default=0.0)
    cost_output: Mapped[float] = mapped_column(Float, default=0.0)
    context_window: Mapped[int] = mapped_column(Integer, default=128000)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    provider: Mapped["Provider"] = relationship("Provider", back_populates="models")
