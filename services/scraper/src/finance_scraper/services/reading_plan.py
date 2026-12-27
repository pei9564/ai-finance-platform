"""Small personal reading plans; independent from read/unread state."""

import json
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from finance_scraper.services import briefing_daily
from finance_scraper.storage.db import get_pool


def week_start():
    day = briefing_daily.today()
    return (day - timedelta(days=day.weekday())).isoformat()


class PlanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    note: str | None = Field(default=None, max_length=2000)
    this_week: bool | None = None
    action: str = Field(default="save", pattern="^(save|keep|remove)$")


async def update(uid, body):
    pool = await get_pool()
    async with pool.acquire() as conn, conn.transaction():
        if not await conn.fetchval("SELECT uid FROM events WHERE uid=$1 FOR UPDATE", uid):
            raise HTTPException(404, "這篇內容已不存在。")
        raw = await conn.fetchval(
            "SELECT state FROM event_reading WHERE event_uid=$1 FOR UPDATE", uid
        )
        state = json.loads(raw) if isinstance(raw, str) else raw or {}
        if state.get("plan_revision", 0) != body.revision:
            raise HTTPException(409, "筆記或閱讀計畫已在另一處更新，請重新整理後再編輯。")
        change = {"plan_revision": body.revision + 1}
        now = datetime.now(UTC).isoformat()
        if body.note is not None:
            change["note"] = body.note.strip()
        if body.this_week is not None:
            change["week_of"] = week_start() if body.this_week else None
            if body.this_week:
                change.update(later=True, hidden=False)
                if not state.get("later"):
                    change["saved_at"] = now
        if body.action == "keep":
            change.update(reviewed_at=now, later=True, hidden=False)
            if not state.get("saved_at"):
                change["saved_at"] = now
        if body.action == "remove":
            change.update(later=False, week_of=None)
        result = await conn.fetchval(
            """INSERT INTO event_reading(event_uid,state) VALUES($1,$2::jsonb)
            ON CONFLICT(event_uid) DO UPDATE SET state=event_reading.state||EXCLUDED.state RETURNING state""",
            uid,
            json.dumps(change),
        )
    return json.loads(result) if isinstance(result, str) else result
