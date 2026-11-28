import asyncio
import os
import tempfile
from typing import AsyncGenerator

# Ensure tests run with hermetic mock voice by default regardless of host .env
os.environ["MOCK_VOICE"] = "true"
os.environ["ALLOWED_ORIGINS"] = '["http://localhost:3000","http://localhost:5173","http://127.0.0.1:3000","http://127.0.0.1:5173","http://localhost:8001","http://127.0.0.1:8001"]'

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
get_settings.cache_clear()

import app.db.seed as db_seed
import app.db.session as db_session
from app.db.seed import seed_database
from app.db.session import Base, get_db
from app.main import app

from sqlalchemy.pool import NullPool

# Create isolated temp database for the test session
_temp_dir = tempfile.mkdtemp(prefix="govai_test_")
_db_path = os.path.join(_temp_dir, "test_session_gov_ai.db")
_test_db_url = f"sqlite+aiosqlite:///{_db_path}"

_test_engine = create_async_engine(
    _test_db_url,
    echo=False,
    poolclass=NullPool,
    connect_args={"check_same_thread": False},
)

@event.listens_for(_test_engine.sync_engine, "connect")
def _set_test_sqlite_pragmas(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()

_test_async_session_maker = async_sessionmaker(
    bind=_test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

# Patch session and seed modules at conftest load time
db_session.engine = _test_engine
db_session.async_session_maker = _test_async_session_maker
db_seed.engine = _test_engine
db_seed.async_session_maker = _test_async_session_maker


async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
    async with _test_async_session_maker() as session:
        yield session


# Override FastAPI dependency for all tests
app.dependency_overrides[get_db] = _override_get_db


@pytest.fixture(autouse=True)
async def cleanup_background_and_sweeper():
    from app.core.rate_limit import global_rate_limiter
    global_rate_limiter.reset()
    yield
    from app.services.background import shutdown_background_tasks
    from app.services.call_sweeper import stop_call_sweeper
    global_rate_limiter.reset()
    await shutdown_background_tasks()
    await stop_call_sweeper()


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """Session-level autouse fixture: sets up temp SQLite DB, runs init_db and seeds."""
    async def init_and_seed():
        async with _test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await seed_database()

    asyncio.run(init_and_seed())

    yield _test_engine

    async def teardown():
        await _test_engine.dispose()

    try:
        asyncio.run(teardown())
    except Exception:
        pass

    try:
        if os.path.exists(_db_path):
            os.remove(_db_path)
        if os.path.exists(_temp_dir):
            os.rmdir(_temp_dir)
    except Exception:
        pass
