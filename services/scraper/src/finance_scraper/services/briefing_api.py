"""Daily reading and explicit, previewable feedback on subscriptions."""

from __future__ import annotations

import asyncio
import json
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from finance_scraper.services import briefing, briefing_daily, reading_plan
from finance_scraper.services.tracking_api import initialize
from finance_scraper.storage import tracking
from finance_scraper.storage.db import get_pool

router = APIRouter(prefix="/api/briefing", tags=["今日待讀"])
UID = Annotated[str, Field(min_length=1, max_length=100)]


@router.get("")
async def get_briefing(
    view: Literal["today", "unread", "later"] = "today",
    group: str = Query(default="", max_length=40),
    projects: bool = False,
    saved_filter: Literal["all", "week", "stale", "notes"] = "all",
    offset: int = Query(default=0, ge=0, le=1500),
):
    await initialize()
    rows = await tracking.list_sources()
    prefs = await briefing.preferences()
    progress = None
    if view == "today":
        cards, progress, limited = await briefing_daily.edition(rows, prefs, group)
    else:
        events, limited = await briefing.candidates(view, saved_filter)
        cards = await asyncio.to_thread(
            briefing.build_briefing, events, rows, prefs, view=view, group=group, projects=projects
        )
    from finance_scraper.services import briefing_notes

    page = cards[offset : offset + 20]
    notes = await briefing_notes.states(page)
    return {
        "items": [{**card, "reading_note": notes.get(card["uid"])} for card in page],
        "progress": progress,
        "week_of": reading_plan.week_start(),
        "total": len(cards),
        "limited": limited,
        "preferences": prefs,
        "groups": sorted({r.get("group") for r in rows if r.get("group")}),
        "needs_attention": sum(r.get("runtime", {}).get("status") == "error" for r in rows),
    }


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["read", "later", "skip"]
    uids: list[UID] = Field(min_length=1, max_length=50)


class ReadState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    read: bool = False
    later: bool = False
    hidden: bool = False


class UndoEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    uid: UID
    before: ReadState
    expected: ReadState


class Undo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entries: list[UndoEntry] = Field(min_length=1, max_length=50)


async def change_states(changes):
    pool = await get_pool()
    results = []
    async with pool.acquire() as conn, conn.transaction():
        ids = sorted(set(c["uid"] for c in changes))
        rows = await conn.fetch(
            "SELECT uid FROM events WHERE uid=ANY($1::text[]) ORDER BY uid FOR UPDATE", ids
        )
        if len(rows) != len(ids):
            raise HTTPException(409, "部分文章已移除，請重新整理清單再操作。")
        for change in sorted(changes, key=lambda c: c["uid"]):
            state = await conn.fetchval(
                "SELECT state FROM event_reading WHERE event_uid=$1 FOR UPDATE", change["uid"]
            )
            decoded = briefing.decode(state)
            previous = {key: bool(decoded.get(key, False)) for key in ("read", "later", "hidden")}
            if "expected" in change and previous != change["expected"]:
                raise HTTPException(409, "閱讀狀態已變更，為保留最新操作，這次沒有復原。")
            patch = dict(change["state"])
            if patch.get("later") and (not decoded.get("later") or not decoded.get("saved_at")):
                from datetime import UTC, datetime

                patch["saved_at"] = datetime.now(UTC).isoformat()
            await conn.execute(
                """INSERT INTO event_reading(event_uid,state) VALUES($1,$2::jsonb)
                ON CONFLICT(event_uid) DO UPDATE SET state=event_reading.state||EXCLUDED.state""",
                change["uid"],
                json.dumps(patch),
            )
            results.append({"uid": change["uid"], "before": previous, "expected": change["state"]})
    return results


@router.post("/state")
async def apply_state(body: Action):
    state = {
        "read": body.action == "read",
        "later": body.action == "later",
        "hidden": body.action == "skip",
    }
    undo = await change_states([{"uid": uid, "state": state} for uid in sorted(set(body.uids))])
    return {"undo": undo}


@router.post("/undo")
async def undo_state(body: Undo):
    if len({r.uid for r in body.entries}) != len(body.entries):
        raise HTTPException(422, "文章清單不能重複。")
    await change_states(
        [
            {"uid": r.uid, "state": r.before.model_dump(), "expected": r.expected.model_dump()}
            for r in body.entries
        ]
    )
    return {"restored": True}


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["follow", "less", "exclude", "unfollow", "unmute"]
    keyword: str = Field(min_length=1, max_length=60)
    source_id: str | None = Field(default=None, max_length=100)

    @field_validator("keyword")
    @classmethod
    def trim_keyword(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("請輸入主題或關鍵字。")
        return value


class ConfirmFeedback(Feedback):
    revision: int = Field(ge=1)


async def feedback_target(body):
    if body.action == "exclude":
        row = next((r for r in await tracking.list_sources() if r["id"] == body.source_id), None)
        if not row:
            raise HTTPException(404, "請選擇要調整的追蹤來源。")
        return row
    return await briefing.preferences()


@router.post("/feedback/preview")
async def preview_feedback(body: Feedback):
    target = await feedback_target(body)
    events, limited = await briefing.candidates("unread")
    rows = await tracking.list_sources()
    matches = []
    for event in events:
        text = briefing.normalized(event["title"] + "\n" + briefing.plain(event.get("body")))
        if briefing.normalized(body.keyword) not in text:
            continue
        if body.action == "exclude" and body.source_id not in {
            r["id"] for r in briefing.match_sources(event, rows)
        }:
            continue
        matches.append({"title": event["title"], "uid": event["uid"]})
    descriptions = {
        "follow": f"提高「{body.keyword}」相關文章的精選優先度，其他文章仍保留。",
        "less": f"降低「{body.keyword}」相關文章的精選優先度，文章仍可在近期未讀查看。",
        "unfollow": f"取消關注「{body.keyword}」，恢復一般排序。",
        "unmute": f"取消降低「{body.keyword}」的優先度，恢復一般排序。",
        "exclude": f'只調整「{target.get("name","")}」：之後收集時排除含「{body.keyword}」的內容，已保存文章不會刪除。',
    }
    return {
        "revision": target["revision"],
        "description": descriptions[body.action],
        "matched_count": len(matches),
        "examples": matches[:5],
        "limited": limited,
    }


@router.post("/feedback")
async def confirm_feedback(body: ConfirmFeedback):
    if body.action == "exclude":
        row = await feedback_target(body)
        words = list(row.get("exclude_keywords", []))
        if briefing.normalized(body.keyword) not in {briefing.normalized(k) for k in words}:
            words.append(body.keyword)
        if len(words) > 12:
            raise HTTPException(422, "這個來源已有 12 個排除詞，請先在來源管理調整。")
        try:
            await tracking.update(row["id"], body.revision, {"exclude_keywords": words})
        except tracking.CatalogConflict as exc:
            raise HTTPException(409, str(exc)) from exc
    else:
        pool = await get_pool()
        async with pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow(
                "SELECT data,revision FROM briefing_preferences WHERE id=1 FOR UPDATE"
            )
            if not row or row["revision"] != body.revision:
                raise HTTPException(409, "偏好已被更新，請重新預覽後再套用。")
            data = briefing.decode(row["data"])
            topics = data.get("topics", [])
            muted = data.get("muted_topics", [])
            key = briefing.normalized(body.keyword)
            if body.action in ("follow", "less", "unfollow"):
                topics = [t for t in topics if briefing.normalized(t) != key]
            if body.action in ("follow", "less", "unmute"):
                muted = [t for t in muted if briefing.normalized(t) != key]
            if body.action == "follow":
                topics.append(body.keyword)
            if body.action == "less":
                muted.append(body.keyword)
            if len(topics) > 20 or len(muted) > 20:
                raise HTTPException(422, "每種偏好最多 20 個主題，請先移除不需要的主題。")
            data.update(topics=topics, muted_topics=muted)
            await conn.execute(
                "UPDATE briefing_preferences SET data=$1::jsonb,revision=revision+1 WHERE id=1",
                json.dumps(data),
            )
    return {"applied": True}


@router.post("/refresh", status_code=202)
async def refresh_pinned():
    from finance_scraper import server

    rows = [r for r in await tracking.list_sources() if r["enabled"] and r.get("pinned")]
    if not rows:
        raise HTTPException(409, "請先到來源管理置頂想定期閱讀的來源。")
    await server.run_pipeline(tracking_ids=[r["id"] for r in rows])
    return {"started": True, "sources": len(rows)}


async def today_cards():
    pool = await get_pool()
    data = briefing.decode(
        await pool.fetchval(
            "SELECT data FROM briefing_editions WHERE day=$1", briefing_daily.today()
        )
    )
    return data.get("cards", [])


class NotesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    retry_uid: UID | None = None


@router.post("/summaries", status_code=202)
async def generate_notes(body: NotesRequest):
    from finance_scraper.services import briefing_notes

    cards = await today_cards()
    if body.retry_uid and body.retry_uid not in {c["uid"] for c in cards}:
        raise HTTPException(404, "這篇不在今日精選中。")
    await briefing_notes.enqueue(cards, body.retry_uid)
    return {"notes": await briefing_notes.states(cards)}


@router.get("/summaries")
async def get_notes():
    from finance_scraper.services import briefing_notes

    return {"notes": await briefing_notes.states(await today_cards())}


class InterestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UID | None = None
    name: str = Field(min_length=1, max_length=80)
    keywords: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(
        min_length=1, max_length=12
    )

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if not value.strip():
            raise ValueError("請描述想追蹤的具體問題。")
        return value.strip()

    @field_validator("keywords")
    @classmethod
    def clean_keywords(cls, values):
        unique = {briefing.normalized(v): v.strip() for v in values if v.strip()}
        if not unique:
            raise ValueError("請至少填寫一個比對關鍵字。")
        return list(unique.values())


class SaveInterest(InterestInput):
    revision: int = Field(ge=1)


@router.post("/interests/preview")
async def preview_interest(body: InterestInput):
    prefs = await briefing.preferences()
    events, limited = await briefing.candidates("unread")
    examples = [
        dict(uid=e["uid"], title=e["title"])
        for e in events
        if briefing.interest_matches(e, [body.model_dump()])
    ]
    return dict(
        revision=prefs["revision"],
        matched_count=len(examples),
        examples=examples[:5],
        limited=limited,
    )


@router.post("/interests")
async def save_interest(body: SaveInterest):
    import uuid

    pool = await get_pool()
    async with pool.acquire() as conn, conn.transaction():
        row = await conn.fetchrow(
            "SELECT data,revision FROM briefing_preferences WHERE id=1 FOR UPDATE"
        )
        if not row or row["revision"] != body.revision:
            raise HTTPException(409, "偏好已更新，請重新預覽再儲存。")
        data = briefing.decode(row["data"])
        entries = data.get("interests", [])
        if body.id and body.id not in {e["id"] for e in entries}:
            raise HTTPException(404, "這個興趣已移除，請重新整理。")
        others = [e for e in entries if e["id"] != body.id]
        if len(others) >= 10:
            raise HTTPException(422, "最多設定 10 個具體興趣，請先整理現有項目。")
        entry = dict(id=body.id or uuid.uuid4().hex, name=body.name, keywords=body.keywords)
        data["interests"] = others + [entry]
        await conn.execute(
            "UPDATE briefing_preferences SET data=$1::jsonb,revision=revision+1 WHERE id=1",
            json.dumps(data, ensure_ascii=False),
        )
    return entry


@router.delete("/interests/{interest_id}")
async def remove_interest(interest_id: str, revision: int = Query(ge=1)):
    pool = await get_pool()
    async with pool.acquire() as conn, conn.transaction():
        row = await conn.fetchrow(
            "SELECT data,revision FROM briefing_preferences WHERE id=1 FOR UPDATE"
        )
        if not row or row["revision"] != revision:
            raise HTTPException(409, "偏好已更新，請重新整理後再移除。")
        data = briefing.decode(row["data"])
        data["interests"] = [e for e in data.get("interests", []) if e["id"] != interest_id]
        await conn.execute(
            "UPDATE briefing_preferences SET data=$1::jsonb,revision=revision+1 WHERE id=1",
            json.dumps(data, ensure_ascii=False),
        )
    return {"removed": True}


@router.patch("/reading-plan/{uid}")
async def save_reading_plan(uid: str, body: reading_plan.PlanInput):
    return await reading_plan.update(uid, body)
