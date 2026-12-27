"""Source discovery and persistent subscriptions; external sites use fixtures."""

import os

import httpx
import pytest

from finance_scraper import server
from finance_scraper.domain import AppConfig
from finance_scraper.services import source_discovery as discovery
from finance_scraper.services.config_service import apply_catalog
from finance_scraper.storage import daily, db, tracking

RSS = b'<rss version="2.0"><channel><title>Fixture feed</title><item><title>First story</title><link>https://example.com/story</link></item></channel></rss>'


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/",
        "http://127.0.0.1/",
        "http://169.254.169.254/",
        "file:///tmp/file",
        "https://user:secret@example.com/",
        "https://example.com:8090/",
    ],
)
def test_private_or_invalid_urls_rejected(url):
    with pytest.raises(discovery.DiscoveryError):
        discovery.normalize_url(url)


def test_discovery_rss_html_podcast_and_youtube(monkeypatch):
    monkeypatch.setattr(discovery, "fetch_public", lambda url: (RSS, url))
    assert discovery.discover("example.com/feed")["preview"][0]["title"] == "First story"
    assert discovery.discover("https://youtube.com/channel/UC" + "a" * 22)["kind"] == "youtube"
    podcast = RSS.replace(
        b"</item>", b'<enclosure url="https://example.com/audio.mp3" type="audio/mpeg" /></item>'
    )
    monkeypatch.setattr(discovery, "fetch_public", lambda url: (podcast, url))
    assert discovery.discover("https://example.com/podcast")["kind"] == "podcast"
    html = b'<html><head><title>News</title><link rel="alternate" type="application/rss+xml" href="/feed" /></head><body></body></html>'
    monkeypatch.setattr(discovery, "fetch_public", lambda url: (html, url))
    result = discovery.discover("example.com")
    assert result["kind"] == "choose_feed"
    assert result["candidates"][0]["url"] == "https://example.com/feed"
    monkeypatch.setattr(
        discovery,
        "fetch_public",
        lambda url: (
            b"<html><body><article><p>"
            + b"A readable article with useful information. " * 20
            + b"</p></article></body></html>",
            url,
        ),
    )
    assert discovery.discover("https://example.com/article")["kind"] == "webpage"


def test_paused_sources_and_page_languages():
    row = dict(
        kind="webpage",
        source="finance",
        name="中文網站",
        url="https://example.com/",
        lang="zh",
        enabled=True,
    )
    config = apply_catalog(AppConfig(repos=[]), [row])
    assert config.finance.web_pages[0].lang == "zh"
    assert config.sources["finance"].enabled
    config = apply_catalog(AppConfig(repos=[]), [{**row, "enabled": False}])
    assert not config.finance.web_pages and not config.sources["finance"].enabled


@pytest.mark.asyncio
async def test_catalog_persistence_conflicts_and_snapshot_changes(monkeypatch):
    dsn = os.getenv("TEST_PG_DSN")
    if not dsn:
        pytest.skip("requires isolated TEST_PG_DSN")
    monkeypatch.setenv("PG_DSN", dsn)
    try:
        await db.init_schema()
        pool = await db.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "TRUNCATE tracked_sources, tracking_state, events, daily_runs CASCADE"
            )
        await tracking.ensure_defaults(AppConfig(repos=[]))
        initial = await tracking.list_sources()
        for row in initial:
            await tracking.delete(row["id"], row["revision"])
        await tracking.ensure_defaults(AppConfig(repos=[]))
        assert not await tracking.list_sources(), "deleted defaults must not return"
        transport = httpx.ASGITransport(app=server.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            payload = dict(
                kind="rss",
                source="finance",
                name="My feed",
                url="https://example.com/feed",
                lang="en",
                enabled=True,
            )
            response = await client.post("/api/tracking", json=payload)
            assert response.status_code == 201, response.text
            row = response.json()
            assert (
                await client.post("/api/tracking", json={**payload, "source": "news"})
            ).status_code == 409
            updated = await client.patch(
                "/api/tracking/" + row["id"],
                json={"revision": row["revision"], "name": "New name", "enabled": False},
            )
            assert updated.status_code == 200
            assert (
                await client.patch(
                    "/api/tracking/" + row["id"],
                    json={"revision": row["revision"], "enabled": True},
                )
            ).status_code == 409
            persisted = (await client.get("/api/tracking")).json()
            assert persisted["sources"][0]["name"] == "New name"
            assert not persisted["sources"][0]["enabled"]
            assert (
                await client.delete("/api/tracking/" + row["id"] + "?revision=2")
            ).status_code == 200
        event = dict(
            uid="snapshot",
            source="news",
            type="Article",
            title="Old",
            url="https://example.com/page",
            created_at="2026-10-04T00:00:00+00:00",
            body="Original",
            body_lang="en",
            processing={"web_page": {"content_sha256": "old"}},
        )
        await daily.upsert_run("2026-10-04", "", [event])
        await daily.upsert_run("2026-10-04", "", [])
        assert await daily.get_event_by_uid(
            "snapshot"
        ), "omitted subscriptions retain saved content"
        await daily.update_event_translation(
            "snapshot", "舊譯文", "舊內容", {"translation": {"input_truncated": False}}
        )
        await daily.update_event_summary("snapshot", "舊摘要", None)
        await daily.upsert_run("2026-10-04", "", [event])
        assert (await daily.get_event_by_uid("snapshot"))["body"] == "舊內容"
        changed = {
            **event,
            "title": "New",
            "body": "New contents",
            "ai_summary": "",
            "processing": {"web_page": {"content_sha256": "new"}},
        }
        await daily.upsert_run("2026-10-04", "", [changed])
        stored = await daily.get_event_by_uid("snapshot")
        assert stored["body"] == "New contents" and stored["ai_summary"] == ""
        assert "translation" not in stored["processing"]
    finally:
        await db.close_pool()


@pytest.mark.asyncio
async def test_health_counts_only_saved_new_content(monkeypatch):
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from finance_scraper.domain import RawNewsEvent

    dsn = os.getenv("TEST_PG_DSN")
    if not dsn:
        pytest.skip("requires isolated TEST_PG_DSN")
    monkeypatch.setenv("PG_DSN", dsn)
    try:
        row = await tracking.create(
            dict(
                kind="rss",
                source="news",
                name="Health",
                url="https://example.com/health",
                lang="en",
                enabled=True,
            )
        )
        event = RawNewsEvent(
            title="New", url="https://example.com/health-story", created_at=datetime.now(UTC)
        )
        before = await tracking.start_collection([row])
        await daily.upsert_run(
            "2026-10-04",
            "",
            [
                {
                    "source": "news",
                    "url": event.url,
                    "title": event.title,
                    "created_at": event.created_at.isoformat(),
                    "type": "Article",
                }
            ],
        )
        collector = SimpleNamespace(row=row, error=None, events=[event])
        await tracking.finish_collection([collector], before)
        saved = next(r for r in await tracking.list_sources() if r["id"] == row["id"])
        assert saved["runtime"]["new_count"] == 1
        content = await tracking.source_content(row)
        assert content["total"] == 1 and content["unread"] == 1
        renamed = await tracking.update(row["id"], row["revision"], {"name": "Renamed health"})
        assert (await tracking.source_content(renamed))["total"] == 1
        before = await tracking.start_collection([row])
        await tracking.finish_collection([collector], before)
        saved = next(r for r in await tracking.list_sources() if r["id"] == row["id"])
        assert saved["runtime"]["new_count"] == 0 and saved["runtime"]["status"] == "success"
        collector.error = "來源讀取失敗"
        await tracking.finish_collection([collector], before)
        saved = next(r for r in await tracking.list_sources() if r["id"] == row["id"])
        assert saved["runtime"]["status"] == "error"
        assert saved["runtime"]["last_success_at"]
    finally:
        await db.close_pool()


def test_schedule_uses_last_attempt_and_skips_paused():
    from datetime import UTC, datetime

    now = datetime(2026, 10, 4, 12, tzinfo=UTC)
    row = dict(
        id="due", enabled=True, schedule_hours=6, updated_at="2026-10-04T00:00:00+00:00", runtime={}
    )
    assert tracking.due_sources([row], now) == [row]
    assert not tracking.due_sources([{**row, "enabled": False}], now)
    assert not tracking.due_sources([{**row, "schedule_hours": 0}], now)
    assert not tracking.due_sources(
        [{**row, "runtime": {"checked_at": "2026-10-04T11:00:00+00:00", "status": "error"}}], now
    )


@pytest.mark.asyncio
async def test_single_source_pipeline_preserves_daily_summary_and_lock(monkeypatch, tmp_path):
    from datetime import UTC, datetime

    from finance_scraper import main
    from finance_scraper.domain import Secrets

    dsn = os.getenv("TEST_PG_DSN")
    if not dsn:
        pytest.skip("requires isolated TEST_PG_DSN")
    monkeypatch.setenv("PG_DSN", dsn)
    monkeypatch.setattr(main, "load_dotenv", lambda: None)
    monkeypatch.setattr(main, "load_secrets", lambda: Secrets(github_token="fixture"))
    config = tmp_path / "config.yaml"
    config.write_text("repos: []")
    monkeypatch.setattr(main, "CONFIG_PATH", config)
    monkeypatch.setattr(
        "finance_scraper.sources.steps.fetch_body.fetch_article_text",
        lambda url: "Fixture article body",
    )
    monkeypatch.setattr(discovery, "fetch_public", lambda url: (RSS, url))
    try:
        pool = await db.get_pool()
        await pool.execute("TRUNCATE tracked_sources,tracking_state,events,daily_runs CASCADE")
        await tracking.ensure_defaults(AppConfig(repos=[]))
        row = await tracking.create(
            dict(
                kind="rss",
                source="news",
                name="Selected",
                url="https://example.com/selected",
                lang="en",
                enabled=True,
            )
        )
        other = await tracking.create(
            dict(
                kind="rss",
                source="news",
                name="Untouched",
                url="https://example.com/untouched",
                lang="en",
                enabled=True,
            )
        )
        today = datetime.now(UTC).date().isoformat()
        monkeypatch.setenv("RUN_DATE", today)
        await daily.upsert_run(today, "Existing complete daily summary", [])
        await main.run_pipeline([row["id"]])
        stored = await daily.load_run(today)
        assert stored["daily_summary"] == "Existing complete daily summary"
        assert len(stored["events"]) == 1
        rows = {r["id"]: r for r in await tracking.list_sources()}
        assert rows[row["id"]]["runtime"]["status"] == "success"
        assert not rows[other["id"]]["runtime"]
        edited = await tracking.update(
            row["id"],
            row["revision"],
            {"include_keywords": ["不存在的詞"], "group": "AI 實作", "pinned": True},
        )
        await main.run_pipeline([row["id"]])
        latest = next(r for r in await tracking.list_sources() if r["id"] == row["id"])
        assert latest["runtime"]["filtered_count"] == 1 and latest["runtime"]["new_count"] == 0
        assert len((await daily.load_run(today))["events"]) == 1
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=server.app), base_url="http://test"
        ) as client:
            response = await client.post(
                "/api/tracking/filter-preview",
                json={
                    "source_id": row["id"],
                    "include_keywords": ["First"],
                    "exclude_keywords": ["story"],
                },
            )
            assert response.status_code == 200, response.text
            assert response.json()["kept"] == 0 and response.json()["total"] == 1
        unchanged = next(r for r in await tracking.list_sources() if r["id"] == row["id"])
        assert unchanged["revision"] == edited["revision"]
        assert unchanged["group"] == "AI 實作" and unchanged["pinned"]
        async with pool.acquire() as conn:
            await conn.execute("SELECT pg_advisory_lock(73628104)")
            try:
                with pytest.raises(RuntimeError, match="正在執行"):
                    await main.run_pipeline([row["id"]])
            finally:
                await conn.execute("SELECT pg_advisory_unlock(73628104)")
    finally:
        await db.close_pool()


def test_keyword_rules_and_image_enclosures(monkeypatch):
    from types import SimpleNamespace

    from finance_scraper.services.subscription_filters import filter_reason

    event = SimpleNamespace(title="AI 半導體更新", body="NVIDIA inference")
    assert filter_reason(event, ["nvidia"], []) is None
    assert filter_reason(event, ["半導體"], []) is None
    assert filter_reason(event, ["AI"], ["Inference"]) is not None
    assert filter_reason(event, ["台積電"], []) is not None
    assert filter_reason(event, [], []) is None
    image = RSS.replace(
        b"</item>", b'<enclosure url="https://example.com/pic.jpg" type="image/jpeg" /></item>'
    )
    monkeypatch.setattr(discovery, "fetch_public", lambda url: (image, url))
    assert discovery.discover("https://example.com/image-feed")["kind"] == "rss"



def test_standalone_server_uses_canonical_app_after_routes_are_defined():
    import subprocess
    import sys
    script = """
import runpy
import uvicorn

def check(target, **kwargs):
    assert target == 'finance_scraper.server:app'
    from finance_scraper import server
    assert callable(server._tracking_schedule_loop)
    assert '/api/reading' in {r.path for r in server.app.routes}
uvicorn.run = check
runpy.run_module('finance_scraper.server', run_name='__main__')
"""
    subprocess.run([sys.executable, '-c', script], check=True, capture_output=True, text=True)


@pytest.mark.asyncio
async def test_tracking_and_platform_routes_coexist(monkeypatch):
    monkeypatch.delenv("TRACKING_SCHEDULER_ENABLED", raising=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=server.app), base_url="http://test"
    ) as client:
        home = await client.get("/")
        for path in ("/tracking", "/tracking/sources"):
            assert f'href="{path}"' in home.text
            assert (await client.get(path)).status_code == 200
        for path in ("/api/monthly-status", "/api/releases-status", "/api/diagnostics"):
            assert (await client.get(path)).status_code == 200
        assert "finance_http_requests_total" in (await client.get("/metrics")).text
        assert (await client.get("/assets/workspace.css")).status_code == 200
    routes = {r.path for r in server.app.routes}
    assert {"/api/transcribe-event", "/api/run-monthly", "/api/run-releases"} <= routes
