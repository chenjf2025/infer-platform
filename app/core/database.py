from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from pathlib import Path

from app.core.config import settings


def _make_absolute_sqlite(url: str) -> str:
    """将相对路径SQLite URL转为绝对路径，兼容aiosqlite"""
    if not url.startswith("sqlite"):
        return url
    # aiosqlite需要4斜杠: sqlite+aiosqlite:////absolute/path
    # 输入: sqlite+aiosqlite:////Users/... (4斜杠 → 保持)
    #       sqlite+aiosqlite:///Users/...  (3斜杠 → 补成4斜杠)
    prefix = "sqlite+aiosqlite://"
    rest = url[len(prefix):]  # //Users/... 或 /Users/... 或 data/app.db
    if rest.startswith("/"):
        # 绝对路径：去掉1个前导斜杠后拼回，保证恰好4斜杠
        # //Users/... → /Users/... → sqlite+aiosqlite:///Users/... (4斜杠 ✓)
        # /Users/...  → Users/...  → sqlite+aiosqlite:///Users/... (4斜杠 ✓)
        stripped = rest[1:] if rest.startswith("//") else rest  # 去1个斜杠，不是lstrip
        return f"sqlite+aiosqlite:///{stripped}"
    else:
        # 相对路径：转绝对后凑成4斜杠
        project_root = Path(__file__).parent.parent.parent
        abs_path = str((project_root / rest).resolve())
        return f"sqlite+aiosqlite:///{abs_path}"


_db_url = _make_absolute_sqlite(settings.DATABASE_URL)
engine = create_async_engine(_db_url, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
