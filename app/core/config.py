from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="INFER_",
        env_file=".env",
        extra="ignore",
    )

    # 数据库
    DATABASE_URL: str = "sqlite+aiosqlite:///home/chenjf/infer-platform/data/infer_platform.db"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # JWT
    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24小时

    # 平台信息
    PLATFORM_NAME: str = "AI推理服务平台"
    PLATFORM_BASE_URL: str = "http://localhost:8000"

    # 默认路由策略
    DEFAULT_ROUTING_STRATEGY: str = "cost"  # cost优先 / latency优先 / mixed

    # 日志脱敏（合规用）
    LOG_REQUEST_CONTENT: bool = False  # True=记录完整内容，False=仅记录元数据
    LOG_RESPONSE_CONTENT: bool = False


settings = Settings()
