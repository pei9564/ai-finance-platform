"""Two-level reading categories and lifetime-independent event assignments."""

from __future__ import annotations

import uuid

import asyncpg

from finance_scraper.storage.db import get_pool
from finance_scraper.storage.tracking import CatalogConflict


async def list_categories():
    rows = await (await get_pool()).fetch(
        "SELECT id, name, parent_id FROM reading_categories ORDER BY lower(name), id"
    )
    return [dict(row) for row in rows]


async def save_category(name, category_id=None, parent_id=None):
    pool = await get_pool()
    try:
        async with pool.acquire() as conn, conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(73628103)")
            if category_id is None:
                if parent_id is not None and not await conn.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM reading_categories WHERE id=$1 AND parent_id IS NULL)",
                    parent_id,
                ):
                    raise CatalogConflict("請選擇有效的主分類，分類最多兩層。")
                row = await conn.fetchrow(
                    "INSERT INTO reading_categories(id,name,parent_id) VALUES($1,$2,$3) RETURNING *",
                    uuid.uuid4().hex, name, parent_id,
                )
            else:
                row = await conn.fetchrow(
                    "UPDATE reading_categories SET name=$2 WHERE id=$1 RETURNING *", category_id, name
                )
                if row is None:
                    return None
                await conn.execute(
                    """UPDATE tracked_sources SET data=data||jsonb_build_object('group',$2::text),
                       revision=revision+1, updated_at=now() WHERE category_id=$1""",
                    category_id, name,
                )
    except asyncpg.UniqueViolationError as exc:
        raise CatalogConflict("這一層已有同名分類。") from exc
    return dict(row)


async def delete_category(category_id):
    pool = await get_pool()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(73628103)")
        await conn.execute(
            """UPDATE tracked_sources SET data=data-'group', category_id=NULL,
               revision=revision+1, updated_at=now()
               WHERE category_id IN (SELECT id FROM reading_categories WHERE id=$1 OR parent_id=$1)""",
            category_id,
        )
        return await conn.execute("DELETE FROM reading_categories WHERE id=$1", category_id) == "DELETE 1"


async def assign_event(uid, category_id):
    pool = await get_pool()
    try:
        return await pool.execute(
            "UPDATE events SET reading_category_id=$2 WHERE uid=$1", uid, category_id
        ) == "UPDATE 1"
    except asyncpg.ForeignKeyViolationError as exc:
        raise CatalogConflict("找不到指定的閱讀分類。") from exc
