"""Source-management API, shared by the reading workspace and collection CLI."""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from finance_scraper.services.config_service import read_base
from finance_scraper.services.source_discovery import DiscoveryError, discover, normalize_url
from finance_scraper.storage import tracking

Keyword = Annotated[str, Field(min_length=1, max_length=60)]

router = APIRouter(prefix="/api/tracking", tags=["追蹤來源"])
CONFIG_PATH = Path(__file__).resolve().parents[3] / "config/repos.yaml"


class PreviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=2000)


class SourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["rss", "youtube", "podcast", "webpage", "github"]
    source: Literal[
        "news", "finance", "youtube_tech", "youtube_fin", "podcast_tech", "podcast_fin", "release"
    ]
    name: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=1, max_length=2000)
    lang: Literal["zh", "en"] = "en"
    enabled: bool = True
    schedule_hours: Literal[0, 1, 3, 6, 12, 24] = 24
    group: str = Field(default="", max_length=40)
    category_id: str | None = Field(default=None, max_length=64)
    pinned: bool = False
    include_keywords: list[Keyword] = Field(default_factory=list, max_length=12)
    exclude_keywords: list[Keyword] = Field(default_factory=list, max_length=12)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("請填寫來源名稱。")
        return value


class EditInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    url: str | None = Field(default=None, min_length=1, max_length=2000)
    source: (
        Literal[
            "news",
            "finance",
            "youtube_tech",
            "youtube_fin",
            "podcast_tech",
            "podcast_fin",
            "release",
            "paper",
        ]
        | None
    ) = None
    lang: Literal["zh", "en"] | None = None
    enabled: bool | None = None
    schedule_hours: Literal[0, 1, 3, 6, 12, 24] | None = None
    group: str | None = Field(default=None, max_length=40)
    category_id: str | None = Field(default=None, max_length=64)
    pinned: bool | None = None
    include_keywords: list[Keyword] | None = Field(default=None, max_length=12)
    exclude_keywords: list[Keyword] | None = Field(default=None, max_length=12)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value):
        if value is not None and not value.strip():
            raise ValueError("請填寫來源名稱。")
        return value.strip() if value is not None else None


def validate_kind(kind, source, url):
    pairs = {
        "rss": ("news", "finance"),
        "webpage": ("news", "finance"),
        "youtube": ("youtube_tech", "youtube_fin"),
        "podcast": ("podcast_tech", "podcast_fin"),
        "github": ("release",),
    }
    if source not in pairs.get(kind, ()):
        raise HTTPException(422, "來源類型與分類不相符，請重新選擇分類。")
    parts = urlsplit(url)
    if kind == "youtube" and (
        parts.hostname != "www.youtube.com"
        or not re.fullmatch(r"/feeds/videos.xml", parts.path)
        or not re.fullmatch(r"channel_id=UC[\w-]{22}", parts.query)
    ):
        raise HTTPException(422, "請先檢查 YouTube 頻道網址，再加入追蹤。")
    if kind == "github" and (
        parts.hostname != "github.com" or not re.fullmatch(r"/[\w.-]+/[\w.-]+", parts.path)
    ):
        raise HTTPException(422, "請使用完整的 GitHub 專案網址。")


async def initialize():
    await tracking.ensure_defaults(read_base(CONFIG_PATH))


@router.get("")
async def list_tracking():
    await initialize()
    await tracking.recover_interrupted()
    rows = await tracking.list_sources()
    for row in rows:
        row["content"] = await tracking.source_content(row, recent_only=True)
    return {"sources": rows, "scheduler_enabled": os.getenv("TRACKING_SCHEDULER_ENABLED", "0") != "0"}


@router.post("/preview")
async def preview_source(body: PreviewInput):
    try:
        return await asyncio.wait_for(asyncio.to_thread(discover, body.url), timeout=25)
    except (DiscoveryError, TimeoutError) as exc:
        raise HTTPException(422, str(exc) or "來源檢查較慢，請稍後再試。") from exc


@router.post("", status_code=201)
async def add_source(body: SourceInput):
    await initialize()
    data = body.model_dump()
    if "category_id" not in body.model_fields_set:
        data.pop("category_id")
    data["group"] = data["group"].strip()
    for key in ("include_keywords", "exclude_keywords"):
        data[key] = list(dict.fromkeys(k.strip() for k in data[key] if k.strip()))
    try:
        data["url"] = normalize_url(data["url"])
    except DiscoveryError as exc:
        raise HTTPException(422, str(exc)) from exc
    validate_kind(data["kind"], data["source"], data["url"])
    data["metadata"] = {}
    try:
        return await tracking.create(data)
    except tracking.CatalogConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.patch("/{source_id}")
async def edit_source(source_id: str, body: EditInput):
    await initialize()
    rows = await tracking.list_sources()
    row = next((item for item in rows if item["id"] == source_id), None)
    if not row:
        raise HTTPException(404, "找不到來源，可能已被移除。")
    changes = body.model_dump(exclude_none=True, exclude={"revision"})
    if "category_id" in body.model_fields_set:
        changes["category_id"] = body.category_id
    for key in ("include_keywords", "exclude_keywords"):
        if key in changes:
            changes[key] = list(dict.fromkeys(k.strip() for k in changes[key] if k.strip()))
    if "group" in changes:
        changes["group"] = changes["group"].strip()
    if row["kind"] != "builtin":
        if "url" in changes:
            try:
                changes["url"] = normalize_url(changes["url"])
            except DiscoveryError as exc:
                raise HTTPException(422, str(exc)) from exc
        validate_kind(row["kind"], changes.get("source", row["source"]), changes.get("url", row["url"]))
    elif "url" in changes or changes.get("source", row["source"]) != row["source"]:
        raise HTTPException(422, "內建來源的網址與收集類型固定。")
    if changes.get("name") and changes["name"] != row["name"]:
        metadata = dict(row.get("metadata", {}))
        metadata["aliases"] = list(dict.fromkeys([*metadata.get("aliases", []), row["name"]]))[-10:]
        changes["metadata"] = metadata
    try:
        return await tracking.update(source_id, body.revision, changes)
    except tracking.CatalogConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.delete("/{source_id}")
async def remove_source(source_id: str, revision: int = Query(ge=1)):
    await initialize()
    try:
        await tracking.delete(source_id, revision)
    except tracking.CatalogConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"deleted": source_id}


@router.post("/{source_id}/check")
async def check_source(source_id: str):
    await initialize()
    rows = await tracking.list_sources()
    row = next((item for item in rows if item["id"] == source_id), None)
    if not row:
        raise HTTPException(404, "找不到來源，可能已被移除。")
    try:
        result = await asyncio.wait_for(asyncio.to_thread(discover, row["url"]), timeout=25)
        return result
    except (DiscoveryError, TimeoutError) as exc:
        raise HTTPException(422, str(exc) or "來源檢查較慢，請稍後再試。") from exc


@router.get("/{source_id}/content")
async def source_articles(
    source_id: str,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10000),
):
    row = next((r for r in await tracking.list_sources() if r["id"] == source_id), None)
    if not row:
        raise HTTPException(404, "找不到來源，可能已被移除。")
    return await tracking.source_content(row, limit, offset, recent_only=True)


@router.post("/{source_id}/collect", status_code=202)
async def collect_source(source_id: str):
    from finance_scraper import server

    row = next((r for r in await tracking.list_sources() if r["id"] == source_id), None)
    if not row:
        raise HTTPException(404, "找不到來源，可能已被移除。")
    if not row["enabled"]:
        raise HTTPException(409, "來源已暫停，請先恢復追蹤。")
    return await server.run_pipeline(tracking_ids=[source_id])


class FilterPreviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str | None = None
    source: SourceInput | None = None
    include_keywords: list[Keyword] = Field(default_factory=list, max_length=12)
    exclude_keywords: list[Keyword] = Field(default_factory=list, max_length=12)


@router.post("/filter-preview")
async def preview_filters(body: FilterPreviewInput):

    from finance_scraper.domain import Secrets
    from finance_scraper.services.collection import SubscriptionCollector
    from finance_scraper.services.subscription_filters import filter_reason

    if body.source_id:
        row = next((r for r in await tracking.list_sources() if r["id"] == body.source_id), None)
        if not row:
            raise HTTPException(404, "找不到來源，可能已被移除。")
    elif body.source:
        row = body.source.model_dump()
        try:
            row["url"] = normalize_url(row["url"])
        except DiscoveryError as exc:
            raise HTTPException(422, str(exc)) from exc
        validate_kind(row["kind"], row["source"], row["url"])
        row.update(id="preview", metadata={})
    else:
        raise HTTPException(422, "請先選擇來源。")
    config = read_base(CONFIG_PATH)
    config.media.per_channel_episodes = 10
    row = {**row, "enabled": True, "include_keywords": [], "exclude_keywords": []}
    collector = SubscriptionCollector(
        row, config, Secrets(github_token=os.environ.get("GITHUB_TOKEN", "")), None, 365, set()
    )
    try:
        events = await asyncio.wait_for(asyncio.to_thread(collector.collect), timeout=30)
    except (Exception, TimeoutError) as exc:
        raise HTTPException(422, collector.error or "預覽較慢，請稍後重試。") from exc
    results = [
        {
            "title": e.title,
            "kept": not (reason := filter_reason(e, body.include_keywords, body.exclude_keywords)),
            "reason": reason,
        }
        for e in events
    ]
    return {"total": len(results), "kept": sum(r["kept"] for r in results), "items": results[:10]}
