"""
database.py — Async PostgreSQL connection setup.

WHY ASYNC?
  Our FastAPI app is async. If we used sync SQLAlchemy, every database
  call would block the entire server while waiting for Postgres.
  With async, FastAPI can handle other requests while waiting for DB.

HOW THE SESSION WORKS:
  get_db() is a FastAPI dependency. When an endpoint function declares
  db: AsyncSession = Depends(get_db), FastAPI automatically:
    1. Opens a DB session before the endpoint runs
    2. Passes it to the function
    3. Commits on success OR rolls back on exception
    4. Closes the session after the response is sent

WHY pool_size=10?
  We maintain 10 persistent connections to Postgres.
  Opening a new connection on every request is expensive.
  The pool reuses existing connections instead.
"""

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings


# The engine manages the actual connection pool to PostgreSQL
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,    # logs SQL queries in development
    pool_pre_ping=True,     # tests connections before use (handles dropped connections)
    pool_size=10,
    max_overflow=20,
)

# Session factory — creates new AsyncSession objects
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,  # objects stay usable after commit
)


class Base(DeclarativeBase):
    """
    All ORM model classes (GenerationJob, SchemaDocument, etc.)
    inherit from this Base. SQLAlchemy uses it to track all tables.
    """
    pass


async def get_db():
    """
    FastAPI dependency that yields one DB session per request.

    Usage in an endpoint:
        async def my_endpoint(db: AsyncSession = Depends(get_db)):
            ...
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
