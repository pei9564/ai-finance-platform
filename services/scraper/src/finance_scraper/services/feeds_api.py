from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException

from finance_scraper.outputs.site_generator import DATA_URL_PREFIX, SOURCE_LABELS
from finance_scraper.services.responses import no_cache_json
from finance_scraper.storage import bookmarks, daily, digests, releases as releases_store, trending

router = APIRouter()
logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


# 已知 collection 的 metadata。新增 collection = 在這裡加一筆，前端會自動列出。
# type 對應前端 renderer dispatch 表（monthly-list / bookmarks）。
COLLECTIONS_REGISTRY: list[dict] = [
    {"key": "trending-repos", "label": "🚀 熱門 AI Repo",
     "type": "monthly-list", "backend": "trending"},
    {"key": "releases",       "label": "📦 GitHub Releases",
     "type": "releases",      "backend": "releases"},
    {"key": "bookmarks",      "label": "⭐ 我的收藏",
     "type": "bookmarks",     "backend": "bookmarks"},
]


@router.get(f"{DATA_URL_PREFIX}manifest.json")
async def manifest():
    dates = await daily.list_dates()
    sources = [{"key": k, "label": v} for k, v in SOURCE_LABELS.items()]
    return no_cache_json({"dates": dates, "sources": sources})


@router.get(DATA_URL_PREFIX + "{date}.json")
async def daily_json(date: str):
    if not _DATE_RE.match(date):
        raise HTTPException(400, "日期格式錯誤")
    data = await daily.load_run(date)
    if data is None:
        raise HTTPException(404, f"找不到日報：{date}")
    return no_cache_json(data)


@router.get("/api/feeds")
async def list_feeds():
    """日報 sidebar 用 — 列出所有 (source, feed_name) 及其總數/缺摘要數。"""
    feeds = await daily.list_feeds()
    return no_cache_json({"feeds": feeds})


@router.get("/api/feeds/events")
async def feed_events(source: str | None = None, feed_name: str | None = None,
                      limit_dates: int = 30, event_uid: str | None = None,
                      category_id: str | None = None):
    """依 feed 撈最近 N 天的事件,server 端已按日期分組。"""
    if source is not None and source not in SOURCE_LABELS:
        raise HTTPException(400, f"未知 source：{source}")
    groups = await daily.load_feed_events(
        source, feed_name, limit_dates, event_uid if category_id is None else None, category_id, recent_only=False,
    )
    return no_cache_json({"source": source, "feed_name": feed_name, "category_id": category_id, "groups": groups})


# ── collections ─────────────────────────────────────────────────────────────
async def _collection_months(coll: dict) -> list[str]:
    if coll["backend"] == "trending":
        return await trending.list_months()
    if coll["backend"] == "bookmarks":
        return await bookmarks.months()
    if coll["backend"] == "releases":
        return []  # releases 不依月份分頁,前端直接 fetch /api/collections/releases
    return []


@router.get("/api/collections")
async def list_collections():
    out = []
    for c in COLLECTIONS_REGISTRY:
        public = {"key": c["key"], "label": c["label"], "type": c["type"]}
        public["months"] = await _collection_months(c)
        out.append(public)
    return no_cache_json({"collections": out})


@router.get("/api/collections/{key}/{month}")
async def get_collection_month(key: str, month: str):
    if not _MONTH_RE.match(month):
        raise HTTPException(400, "月份格式錯誤")
    coll = next((c for c in COLLECTIONS_REGISTRY if c["key"] == key), None)
    if coll is None:
        raise HTTPException(404, "未知 collection")
    if coll["backend"] == "trending":
        data = await trending.load_month(month)
        if data is None:
            raise HTTPException(404, "找不到該月份")
        return no_cache_json(data)
    if coll["backend"] == "bookmarks":
        items = await bookmarks.list_by_month(month)
        return no_cache_json({"month": month, "count": len(items), "items": items})
    raise HTTPException(404, "未知 backend")


@router.get("/api/collections/releases")
async def get_releases_collection(days: int = 180):
    """回傳近 N 天 releases,前端負責依 repo 分組與排序。"""
    if days < 1 or days > 3650:
        raise HTTPException(400, "days 必須在 1..3650")
    items = await releases_store.list_recent(days=days)
    return no_cache_json({"days": days, "count": len(items), "items": items})


@router.get("/api/collections/bookmarks/{month}/digest")
async def get_bookmark_digest(month: str):
    if not _MONTH_RE.match(month):
        raise HTTPException(400, "月份格式錯誤")
    cached = await digests.get("bookmarks", month)
    if cached:
        return no_cache_json({
            "digest": cached["digest_text"],
            "model": cached.get("model"),
            "source_count": cached.get("source_count"),
            "generated_at": cached.get("generated_at"),
        })
    return no_cache_json({"digest": None, "generated_at": None})


@router.post("/api/collections/bookmarks/{month}/digest")
async def post_bookmark_digest(month: str):
    if not _MONTH_RE.match(month):
        raise HTTPException(400, "月份格式錯誤")
    try:
        return no_cache_json(await _generate_bookmark_digest(month))
    except Exception as e:
        logger.exception("產生摘要失敗")
        raise HTTPException(500, str(e))


async def _generate_bookmark_digest(month: str) -> dict:
    """同步產生並寫入該月收藏的 LLM 回顧；回傳同 GET 的格式。"""
    import yaml
    from dotenv import load_dotenv

    from finance_scraper.domain import AppConfig
    from finance_scraper.infrastructure import LLMGatewayClient
    from finance_scraper.processing.bookmark_digest import BookmarkDigester

    items = await bookmarks.list_by_month(month)
    if not items:
        return {"digest": None, "generated_at": None, "source_count": 0}

    load_dotenv()
    with open(PROJECT_ROOT / "config" / "repos.yaml", encoding="utf-8") as f:
        cfg = AppConfig(**yaml.safe_load(f))
    llm = LLMGatewayClient(cfg.ai)

    # Digester 是同步呼叫；丟 thread 避免擋 event loop
    digest_text = await asyncio.to_thread(BookmarkDigester(llm).digest, month, items)
    model = getattr(llm, "model", None) or None
    await digests.set("bookmarks", month, digest_text, model, len(items))
    cached = await digests.get("bookmarks", month) or {}
    return {
        "digest": digest_text,
        "model": cached.get("model"),
        "source_count": cached.get("source_count", len(items)),
        "generated_at": cached.get("generated_at"),
    }
