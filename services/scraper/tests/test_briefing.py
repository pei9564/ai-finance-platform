"""Daily selection behavior and transactional feedback use isolated PostgreSQL."""

import os
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from finance_scraper import server
from finance_scraper.services import briefing
from finance_scraper.storage import daily, db, reading, tracking

NOW = datetime(2026, 10, 4, 12, tzinfo=UTC)


def event(uid, title="A carefully reported update about semiconductor manufacturing", **kwargs):
    return dict(
        uid=uid,
        title=title,
        url="https://example.com/" + uid,
        created_at=NOW,
        event_type="Article",
        source="news",
        body="Useful background. More details.",
        ai_summary="",
        state={},
        processing={},
        feed_name="Fixture",
        **kwargs,
    )


def test_conservative_grouping_preserves_numbers_and_versions():
    first = event("a")
    same = event("b")
    assert len(briefing.group_reports([first, same])) == 1
    assert (
        len(
            briefing.group_reports(
                [
                    event("x", "Company results report EPS 1.2 and a strong outlook"),
                    event("y", "Company results report EPS 12 and a strong outlook"),
                ]
            )
        )
        == 2
    )
    old = {**same, "created_at": NOW - timedelta(days=4)}
    assert not briefing.similar(first, old)
    release = {**first, "event_type": "Release"}
    assert not briefing.similar(release, {**same, "event_type": "Release"})
    assert briefing.similar(first, {**same, "url": first["url"] + "?utm_source=email#headline"})


def test_excerpts_strip_markup_and_identify_source():
    text, label = briefing.excerpt({"body": "<script>alert(1)</script><p>真實內容。下一句。</p>"})
    assert text == "真實內容。" and label == "原文摘錄"
    assert briefing.excerpt({"ai_summary": "已產生摘要。其餘。"}) == ("已產生摘要。", "摘要重點")
    assert briefing.excerpt({})[1] == "尚無摘要"


def test_selection_is_bounded_diverse_and_respects_reading_choices():
    sources = [
        dict(
            id=str(i),
            revision=1,
            name="Feed " + str(i),
            source="news",
            kind="rss",
            url="https://example.com/feed" + str(i),
            enabled=True,
            pinned=i == 0,
            group="AI",
        )
        for i in range(6)
    ]
    rows = [
        event(str(i), f"Independent report number {i}", tracking_ids=[str(i % 6)])
        for i in range(25)
    ]
    cards = briefing.build_briefing(rows, sources, {}, now=NOW)
    assert len(cards) == 10
    assert len({card["sources"][0]["id"] for card in cards}) >= 5
    assert "置頂來源" in cards[0]["reasons"]
    assert (
        briefing.build_briefing(
            [
                {**rows[0], "state": {"read": True}},
                {**rows[1], "state": {"hidden": True}},
                {**rows[2], "state": {"later": True}},
            ],
            sources,
            {},
            now=NOW,
        )
        == []
    )
    release = {**rows[0], "source": "release", "event_type": "Release"}
    assert not briefing.build_briefing([release], sources, {}, now=NOW)
    assert briefing.build_briefing([release], sources, {}, projects=True, now=NOW)
    later = briefing.build_briefing(
        [{**release, "state": {"later": True}}], sources, {}, view="later", now=NOW
    )
    assert len(later) == 1


def test_topics_change_rank_without_hiding_articles():
    rows = [event("a", "An AI practical guide"), event("b", "A financial policy update")]
    cards = briefing.build_briefing(
        rows, [], {"topics": ["financial"], "muted_topics": ["AI"]}, now=NOW
    )
    assert [r["uid"] for r in cards] == ["b", "a"]
    assert "financial" in cards[0]["reasons"][0]
    assert "降低優先度" in cards[1]["reasons"][-1]


@pytest.mark.asyncio
async def test_feedback_preview_confirmation_conflicts_and_group_undo(monkeypatch):
    dsn = os.getenv("TEST_PG_DSN")
    if not dsn:
        pytest.skip("requires isolated TEST_PG_DSN")
    monkeypatch.setenv("PG_DSN", dsn)
    try:
        pool = await db.get_pool()
        await pool.execute(
            "TRUNCATE briefing_editions,briefing_preferences,tracked_sources,tracking_state,events,daily_runs CASCADE"
        )
        row = await tracking.create(
            dict(
                kind="rss",
                source="news",
                name="Fixture",
                url="https://example.com/briefing",
                lang="en",
                enabled=True,
                pinned=True,
            )
        )
        now = datetime.now(UTC)
        day = now.date().isoformat()
        title = "AI infrastructure deployment receives a new practical guide"
        events = [
            dict(
                uid=uid,
                source="news",
                type="Article",
                title=title,
                url="https://example.com/" + uid,
                body="AI practical context.",
                created_at=now.isoformat(),
                feed_name="Fixture",
                processing={"tracking_id": row["id"]},
            )
            for uid in ("brief-a", "brief-b")
        ]
        await daily.upsert_run(day, "", events)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=server.app), base_url="http://test"
        ) as client:
            # A direct article link survives leaving the recent-date window or clearing later.
            assert (await client.get("/api/feeds/events?limit_dates=0")).json()["groups"] == []
            linked = (await client.get("/api/feeds/events?limit_dates=0&event_uid=brief-a")).json()
            assert [e["uid"] for g in linked["groups"] for e in g["events"]] == ["brief-a"]
            digest = (await client.get("/api/briefing")).json()
            assert len(digest["items"]) == 1 and len(digest["items"][0]["uids"]) == 2
            proposed = {"action": "follow", "keyword": "AI"}
            preview = (await client.post("/api/briefing/feedback/preview", json=proposed)).json()
            assert preview["matched_count"] == 2
            assert "AI" not in (await briefing.preferences())["topics"]
            result = await client.post(
                "/api/briefing/feedback", json={**proposed, "revision": preview["revision"]}
            )
            assert result.status_code == 200
            assert "AI" in (await briefing.preferences())["topics"]
            assert (
                await client.post(
                    "/api/briefing/feedback", json={**proposed, "revision": preview["revision"]}
                )
            ).status_code == 409
            exclude = {"action": "exclude", "keyword": "AI", "source_id": row["id"]}
            preview = (await client.post("/api/briefing/feedback/preview", json=exclude)).json()
            assert (
                await client.post(
                    "/api/briefing/feedback", json={**exclude, "revision": preview["revision"]}
                )
            ).status_code == 200
            assert next(r for r in await tracking.list_sources() if r["id"] == row["id"])[
                "exclude_keywords"
            ] == ["AI"]
            assert (await client.get("/api/briefing")).json()[
                "items"
            ], "existing articles must remain after excluding future content"
            action = await client.post(
                "/api/briefing/state", json={"action": "later", "uids": ["brief-a", "brief-b"]}
            )
            assert action.status_code == 200
            assert (await client.get("/api/briefing")).json()["items"] == []
            assert len((await client.get("/api/briefing?view=later")).json()["items"]) == 1
            undo = action.json()["undo"]
            assert (
                await client.post("/api/briefing/undo", json={"entries": undo})
            ).status_code == 200
            assert len((await client.get("/api/briefing")).json()["items"]) == 1
            action = await client.post(
                "/api/briefing/state", json={"action": "skip", "uids": ["brief-a", "brief-b"]}
            )
            await reading.update("brief-a", {"read": True})
            assert (
                await client.post("/api/briefing/undo", json={"entries": action.json()["undo"]})
            ).status_code == 409
            states = await reading.list_states()
            assert states["brief-b"]["hidden"], "failed undo must be atomic"
            assert (
                await client.post(
                    "/api/briefing/state", json={"action": "skip", "uids": ["brief-a", "missing"]}
                )
            ).status_code == 409
    finally:
        await db.close_pool()


def test_daily_rows_keep_first_occurrence_and_original_position():
    rows = daily._event_rows(NOW.date(), [event("a"), event("a", "duplicate"), event("b")])
    assert [(row[0], row[2]) for row in rows] == [("a", 0), ("b", 2)]
    assert rows[0][7] == event("a")["title"]


@pytest.mark.parametrize("failed,updated,error", [(1, 1, None), (2, 0, "翻譯失敗:2/2(查 server log)")])
async def test_day_operation_reports_only_total_failure(monkeypatch, failed, updated, error):
    from types import SimpleNamespace

    async def load():
        return None, SimpleNamespace(ai=None)

    async def operation(llm, ai, progress):
        progress["done"] = 2
        return {"failed": failed, "updated": updated, "total": 2}

    monkeypatch.setattr(server, "_run_state", {"running": True})
    monkeypatch.setattr(server, "_load_llm", load)
    await server._run_day_operation(operation, "翻譯", "translate-day")
    assert server._run_state == {"running": False, "progress": {"done": 2}, "error": error}
