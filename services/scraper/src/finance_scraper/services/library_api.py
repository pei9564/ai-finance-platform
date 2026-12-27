from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from finance_scraper.services.responses import no_cache_json
from finance_scraper.storage import bookmarks, daily

router = APIRouter()


# ── bookmarks ───────────────────────────────────────────────────────────────
@router.get("/api/bookmarks/uids")
async def bookmark_uids():
    uids = sorted(await bookmarks.list_uids())
    return no_cache_json({"uids": uids})


class BookmarkRequest(BaseModel):
    """前端送整包 daily event 物件;這裡只強制驗證收藏必要的三欄,其餘欄位
    (uid / repo / feed_name / categories / created_at ...)以 extra=allow 原樣透傳給 storage。"""
    model_config = ConfigDict(extra="allow")
    source: str = Field(min_length=1)
    url: str = Field(min_length=1)
    title: str = Field(min_length=1)


@router.post("/api/bookmarks", status_code=201)
async def add_bookmark(payload: BookmarkRequest):
    return no_cache_json(await bookmarks.add(payload.model_dump()))


@router.delete("/api/bookmarks/{uid}")
async def delete_bookmark(uid: str):
    if not uid:
        raise HTTPException(400, "缺少 uid")
    ok = await bookmarks.remove(uid)
    if not ok:
        raise HTTPException(404, "找不到 uid")
    return no_cache_json({"deleted": True})


@router.delete("/api/events/{uid}")
async def delete_event(uid: str, remove_bookmark: bool = False):
    """預設保留收藏，只有使用者明確選擇時才同步移除。"""
    if not uid:
        raise HTTPException(400, "缺少 uid")
    ok = await daily.delete_event(uid, remove_bookmark=remove_bookmark)
    if not ok:
        raise HTTPException(404, "找不到事件")
    return no_cache_json({"deleted": True})


@router.get('/api/events/{uid}/export')
async def export_event(uid: str, format: str = 'json'):
    event = await daily.get_event_by_uid(uid)
    if event is None:
        raise HTTPException(404, 'event not found')
    if format == 'json':
        content, media, ext = json.dumps(event, ensure_ascii=False, indent=2), 'application/json', 'json'
    elif format == 'markdown':
        # Original text appears once in its own section, keeping metadata readable.
        meta = dict(event.get('processing') or {})
        original = meta.pop('original_body', None)
        provenance = json.dumps(meta, ensure_ascii=False, indent=2)
        content = ('# ' + event['title'] + '\n\n來源：' + event['url'] +
                   '\n\n發佈時間：' + event['created_at'] + '\n\n## 處理紀錄\n\n```json\n' + provenance +
                   '\n```\n\n## 摘要\n\n' + (event.get('ai_summary') or '') +
                   '\n\n## 內文／逐字稿\n\n' + (event.get('body') or ''))
        if original:
            content += '\n\n## 翻譯前原文\n\n' + original
        media, ext = 'text/markdown', 'md'
    else:
        raise HTTPException(422, 'format: json / markdown')
    return Response(content, media_type=media,
                    headers={'Content-Disposition': f'attachment; filename="event.{ext}"'})


class ReadingRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    read: bool | None = None
    later: bool | None = None
    hidden: bool | None = None


def _reading_flags(state):
    """Keep note content and timestamps out of the public reading flags."""
    return {key: state[key] for key in ("read", "later", "hidden") if key in state}


@router.get('/api/reading')
async def reading_states():
    from finance_scraper.storage import reading
    states = await reading.list_states()
    return no_cache_json({uid: _reading_flags(state) for uid, state in states.items()})


@router.patch('/api/events/{uid}/reading')
async def set_reading(uid: str, payload: ReadingRequest):
    from finance_scraper.storage import reading
    state = await reading.update(uid, payload.model_dump(exclude_none=True))
    if state is None:
        raise HTTPException(404, '找不到內容')
    return no_cache_json(_reading_flags(state))
