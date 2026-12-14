from collections.abc import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.config import get_settings

settings = get_settings()

# When connecting through PgBouncer in transaction pooling mode, NullPool avoids
# prepared-statement / pooled-connection mismatches across async event loops.
use_null_pool = bool(settings.pgbouncer_host)

engine = create_async_engine(
    settings.async_database_url,
    echo=False,
    poolclass=NullPool if use_null_pool else None,
    pool_pre_ping=True,
    pool_size=20 if not use_null_pool else 0,
    max_overflow=10 if not use_null_pool else 0,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()