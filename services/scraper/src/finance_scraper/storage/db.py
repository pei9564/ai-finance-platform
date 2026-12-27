"""Postgres 連線池 + schema — 所有 storage repository 共用。

連線設定走單一 `PG_DSN` 環境變數，例如 postgresql://user:pass@host:5432/db。
Alembic 管理 schema，啟動時確認版本並補齊中文來源語言。
"""
from __future__ import annotations

import asyncio
import logging
import os

import asyncpg

logger = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None
_pool_lock = asyncio.Lock()
_initialized = False


_BACKFILL_LANGUAGE = """
UPDATE events SET body_lang = 'zh'
WHERE body_lang IS NULL AND feed_name IN (
  '經濟日報 國際', '經濟日報 焦點',
  '老王愛說笑', '游庭皓的財經皓角', '清流君', '財女珍妮'
);
"""


def _dsn() -> str:
    dsn = os.environ.get("PG_DSN")
    if not dsn:
        raise RuntimeError("缺少 PG_DSN 環境變數（例如 postgresql://user:pass@host:5432/db）")
    return dsn


async def get_pool() -> asyncpg.Pool:
    """全域 asyncpg pool — 第一次呼叫時建立並執行 init_schema。"""
    global _pool
    if _pool is not None:
        return _pool
    async with _pool_lock:
        if _pool is None:
            pool = await asyncpg.create_pool(_dsn(), min_size=1, max_size=10)
            logger.info("PG 連線池建立完成")
            try:
                await _init_schema_with(pool)
            except BaseException:
                await pool.close()
                raise
            _pool = pool
    return _pool


async def close_pool() -> None:
    global _pool, _initialized
    if _pool is not None:
        await _pool.close()
        _pool = None
        _initialized = False


async def _init_schema_with(pool: asyncpg.Pool) -> None:
    global _initialized
    if _initialized:
        return
    async with pool.acquire() as conn:
        if not await conn.fetchval("SELECT version_num FROM public.alembic_version WHERE version_num = '0002'"):
            raise RuntimeError("Alembic migration required")
        await conn.execute(_BACKFILL_LANGUAGE)
    _initialized = True
    logger.info("PG schema 檢查完成")


async def init_schema() -> None:
    pool = await get_pool()
    await _init_schema_with(pool)


def run_sync(coro):
    """同步腳本（CLI）跑單次 async 工作；不要在 server / event loop 中呼叫。"""
    return asyncio.run(coro)
