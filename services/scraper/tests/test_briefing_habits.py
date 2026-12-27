"""Persistent reading routines, tested against an isolated database."""

import asyncio
import os
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import pytest_asyncio

from finance_scraper import server
from finance_scraper.services import briefing_daily
from finance_scraper.storage import daily, db


@pytest_asyncio.fixture
async def client(monkeypatch):
    dsn = os.getenv("TEST_PG_DSN")
    if not dsn:
        pytest.skip("requires isolated TEST_PG_DSN")
    monkeypatch.setenv("PG_DSN", dsn)
    pool = await db.get_pool()
    await pool.execute(
        "TRUNCATE briefing_editions,briefing_preferences,tracked_sources,tracking_state,events,daily_runs CASCADE"
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=server.app), base_url="http://test"
    ) as c:
        yield c
    await db.close_pool()


async def seed(count=12):
    now = datetime.now(UTC)
    await daily.upsert_run(
        now.date().isoformat(),
        "",
        [
            dict(
                uid=f"habit-{i}",
                source="news",
                type="Article",
                title=f"Independent article number {i}",
                url=f"https://example.com/{i}",
                created_at=now.isoformat(),
                body="Useful factual source material.",
                feed_name="Fixture",
            )
            for i in range(count)
        ],
    )


@pytest.mark.asyncio
async def test_daily_edition_is_fixed_shared_and_finishes(client, monkeypatch):
    await seed()
    responses = await asyncio.wait_for(
        asyncio.gather(*(client.get("/api/briefing") for _ in range(16))), timeout=10
    )
    first = responses[0].json()
    assert len(first["items"]) == 8
    assert all(first["items"] == response.json()["items"] for response in responses)
    ids = [r["uid"] for r in first["items"]]
    read = await client.post("/api/briefing/state", json={"action": "read", "uids": [ids[0]]})
    updated = (await client.get("/api/briefing")).json()
    assert [r["uid"] for r in updated["items"]] == ids[1:]
    assert updated["progress"]["read"] == 1 and updated["progress"]["total"] == 8
    await client.post("/api/briefing/state", json={"action": "skip", "uids": ids[1:]})
    done = (await client.get("/api/briefing")).json()
    assert done["items"] == [] and done["progress"]["complete"]
    await client.post("/api/briefing/undo", json={"entries": read.json()["undo"]})
    assert (await client.get("/api/briefing")).json()["items"][0]["uid"] == ids[0]
    tomorrow = briefing_daily.today() + timedelta(days=1)
    monkeypatch.setattr(briefing_daily, "today", lambda: tomorrow)
    new = (await client.get("/api/briefing")).json()
    assert new["progress"]["day"] == tomorrow.isoformat() and len(new["items"]) == 5


@pytest.mark.asyncio
async def test_empty_edition_can_receive_first_collection(client):
    assert not (await client.get("/api/briefing")).json()["items"]
    await seed(1)
    assert len((await client.get("/api/briefing")).json()["items"]) == 1


@pytest.mark.asyncio
async def test_notes_are_bounded_cached_cited_and_retryable(client, monkeypatch):
    import json
    from types import SimpleNamespace

    from finance_scraper.services import briefing_notes

    await seed()
    pool = await db.get_pool()
    await pool.execute(
        "UPDATE events SET body='Useful factual source material. Further context is available in this report.'"
    )
    selected = (await client.get("/api/briefing")).json()["items"]
    calls = []

    class Gateway:
        def chat(self, prompt, **kwargs):
            calls.append(prompt)
            return json.dumps(
                {
                    "what": "文章提供事實資料。",
                    "detail": "可閱讀報告中的更多背景。",
                    "evidence_id": 2,
                }
            )

    async def gateway():
        return Gateway(), SimpleNamespace(ai=SimpleNamespace(vllm_enabled=True))

    monkeypatch.setattr(server, "_load_llm", gateway)
    await client.post("/api/briefing/summaries", json={})
    assert await pool.fetchval("SELECT count(*) FROM briefing_notes") == 8
    await asyncio.gather(briefing_notes.process_one(), briefing_notes.process_one())
    while await briefing_notes.process_one():
        pass
    assert len(calls) == 8
    longer = briefing_notes.parse_note(
        json.dumps(
            {"what": "消息。", "detail": "有用的完整背景。" * 30, "evidence_id": [1, 2, 3, 4, 5, 6]}
        ),
        "One\nTwo\nThree\nFour\nFive\nSix",
    )
    assert len(longer["detail"]) > 180
    assert longer["quote"] == "One\n\nTwo\n\nThree" and "另有 3 段引用" in longer["citation_note"]
    assert (
        briefing_notes.parse_note(
            json.dumps({"what": "消息。", "detail": "背景。", "evidence_id": [1, 2]}),
            "Title\nSource.",
        )["quote"]
        == "Title\n\nSource."
    )
    for invalid in ([], [True], [1, 999], [1, 2, 3, 4]):
        with pytest.raises(ValueError):
            briefing_notes.parse_note(
                json.dumps({"what": "消息。", "detail": "背景。", "evidence_id": invalid}),
                "Title\nSource.",
            )
    assert (
        briefing_notes.parse_note(
            json.dumps({"what": "新的消息。", "detail": "進一步資訊。", "evidence_id": 2}),
            "Headline\nExact source sentence. Another sentence.",
        )["quote"]
        == "Exact source sentence."
    )
    with pytest.raises(ValueError):
        briefing_notes.parse_note(
            json.dumps({"what": "消息。", "detail": "資訊。", "evidence_id": 999}), "Source"
        )
    await client.post("/api/briefing/summaries", json={})
    assert not await briefing_notes.process_one()
    notes = (await client.get("/api/briefing/summaries")).json()["notes"]
    assert all(
        n["status"] == "ready" and n["data"]["what"] == "文章提供事實資料。" for n in notes.values()
    )
    uid = selected[0]["uid"]
    await pool.execute(
        "UPDATE briefing_notes SET status='error',attempts=2 WHERE event_uid=$1", uid
    )
    await client.post("/api/briefing/summaries", json={"retry_uid": uid})
    await briefing_notes.process_one()
    assert len(calls) == 9
    await pool.execute("UPDATE briefing_notes SET status='error' WHERE event_uid=$1", uid)
    await client.post("/api/briefing/summaries", json={"retry_uid": uid})
    assert not await briefing_notes.process_one()
    blocked = (await client.get("/api/briefing/summaries")).json()["notes"][uid]
    assert not blocked["can_retry"] and blocked["retry_after"]
    await pool.execute(
        "UPDATE briefing_notes SET started_at=now()-interval '25 hours' WHERE event_uid=$1", uid
    )
    assert (await client.get("/api/briefing/summaries")).json()["notes"][uid]["can_retry"]
    await client.post("/api/briefing/summaries", json={"retry_uid": uid})
    assert await briefing_notes.process_one()
    assert len(calls) == 10
    assert await pool.fetchval("SELECT attempts FROM briefing_notes WHERE event_uid=$1", uid) == 1

    with pytest.raises(ValueError):
        briefing_notes.parse_note(
            json.dumps({"what": "新消息。", "detail": "內容。", "quote": "invented evidence"}),
            "Real source",
        )
    assert (
        await client.post("/api/briefing/summaries", json={"retry_uid": "not-today"})
    ).status_code == 404


@pytest.mark.asyncio
async def test_notes_handle_missing_body_bad_model_and_interrupted_jobs(client, monkeypatch):
    from types import SimpleNamespace

    from finance_scraper.services import briefing_notes

    await seed(2)
    pool = await db.get_pool()
    await pool.execute("UPDATE events SET body='' WHERE uid='habit-0'")
    await pool.execute("UPDATE events SET body=repeat('Real source. ',10) WHERE uid='habit-1'")
    await client.get("/api/briefing")
    await client.post("/api/briefing/summaries", json={})

    class BadGateway:
        def chat(self, *args, **kwargs):
            return "not JSON"

    async def gateway():
        return BadGateway(), SimpleNamespace(ai=SimpleNamespace(vllm_enabled=True))

    monkeypatch.setattr(server, "_load_llm", gateway)
    await briefing_notes.process_one()
    notes = (await client.get("/api/briefing/summaries")).json()["notes"]
    assert notes["habit-0"]["status"] == "insufficient"
    assert notes["habit-1"]["status"] == "error"
    await pool.execute(
        "UPDATE briefing_notes SET status='running',started_at=now()-interval '20 minutes' WHERE event_uid='habit-1'"
    )
    assert not await briefing_notes.process_one()
    assert (await client.get("/api/briefing/summaries")).json()["notes"]["habit-1"]["can_retry"]


@pytest.mark.asyncio
async def test_interests_preview_edit_delete_and_filter_next_edition(client, monkeypatch):
    from finance_scraper.services import briefing

    await seed(3)
    pool = await db.get_pool()
    await pool.execute(
        "UPDATE events SET title='Deploy k3s across two computers' WHERE uid='habit-0'"
    )
    proposed = {"name": "兩台電腦跑 k3s", "keywords": [" k3s ", "Kubernetes", "k3s"]}
    preview = (await client.post("/api/briefing/interests/preview", json=proposed)).json()
    assert preview["matched_count"] == 1
    assert not (await briefing.preferences()).get("interests")
    saved = (
        await client.post(
            "/api/briefing/interests", json={**proposed, "revision": preview["revision"]}
        )
    ).json()
    assert saved["keywords"] == ["k3s", "Kubernetes"]
    assert (
        await client.post(
            "/api/briefing/interests", json={**proposed, "revision": preview["revision"]}
        )
    ).status_code == 409
    digest = (await client.get("/api/briefing")).json()
    assert len(digest["items"]) == 1 and digest["items"][0]["uid"] == "habit-0"
    assert "兩台電腦跑 k3s" in digest["items"][0]["reasons"][0]
    assert len((await client.get("/api/briefing?view=unread")).json()["items"]) == 3
    revision = (await briefing.preferences())["revision"]
    await client.post(
        "/api/briefing/interests",
        json={**saved, "keywords": ["absent-topic"], "revision": revision},
    )
    assert len((await client.get("/api/briefing")).json()["items"]) == 1, "today remains fixed"
    tomorrow = briefing_daily.today() + timedelta(days=1)
    monkeypatch.setattr(briefing_daily, "today", lambda: tomorrow)
    assert not (await client.get("/api/briefing")).json()[
        "items"
    ], "never fill with irrelevant content"
    revision = (await briefing.preferences())["revision"]
    assert (
        await client.delete(f"/api/briefing/interests/{saved['id']}?revision={revision}")
    ).status_code == 200
    assert len((await client.get("/api/briefing")).json()["items"]) == 3
    assert not briefing.interest_matches(
        {"title": "A chair and an email", "body": ""}, [{"name": "AI", "keywords": ["AI"]}]
    )


@pytest.mark.asyncio
async def test_weekly_plans_notes_conflicts_and_retention(client, monkeypatch):
    from finance_scraper.services import reading_plan

    await seed(2)
    path = "/api/briefing/reading-plan/habit-0"
    result = await client.patch(
        path, json={"revision": 0, "note": "用來改善我的 STT", "this_week": True}
    )
    assert result.status_code == 200
    saved = result.json()
    assert saved["week_of"] == reading_plan.week_start() and saved["later"]
    assert (await client.patch(path, json={"revision": 0, "note": "overwrite"})).status_code == 409
    assert (
        len((await client.get("/api/briefing?view=later&saved_filter=week")).json()["items"]) == 1
    )
    await client.post("/api/briefing/state", json={"uids": ["habit-0"], "action": "read"})
    cards = (await client.get("/api/briefing?view=later&saved_filter=notes")).json()["items"]
    assert cards[0]["plans"][0]["note"] == "用來改善我的 STT" and cards[0]["plans"][0]["read"]
    await client.patch(path, json={"revision": 1, "action": "remove"})
    assert not (await client.get("/api/briefing?view=later&saved_filter=week")).json()["items"]
    assert (await client.get("/api/briefing?view=later&saved_filter=notes")).json()["items"]
    pool = await db.get_pool()
    old = briefing_daily.today() - timedelta(days=30)
    await pool.execute("INSERT INTO daily_runs(date) VALUES($1)", old)
    await pool.execute("UPDATE events SET date=$1 WHERE uid='habit-0'", old)
    await daily.prune_before(briefing_daily.today() - timedelta(days=7))
    assert not await pool.fetchval("SELECT uid FROM events WHERE uid='habit-0'")
    assert (await client.patch(path, json={"revision": 3, "note": "gone"})).status_code == 404


@pytest.mark.asyncio
async def test_stale_saved_review_and_week_rollover(client, monkeypatch):
    import json

    from finance_scraper.services import reading_plan

    await seed(1)
    pool = await db.get_pool()
    old = (datetime.now(UTC) - timedelta(days=20)).isoformat()
    await pool.execute(
        "INSERT INTO event_reading(event_uid,state) VALUES('habit-0',$1::jsonb)",
        json.dumps({"later": True, "saved_at": old}),
    )
    assert (await client.get("/api/briefing?view=later&saved_filter=stale")).json()["items"]
    await client.patch(
        "/api/briefing/reading-plan/habit-0",
        json={"revision": 0, "action": "keep", "this_week": True},
    )
    assert not (await client.get("/api/briefing?view=later&saved_filter=stale")).json()["items"]
    previous = reading_plan.week_start()
    next_week = briefing_daily.today() + timedelta(days=7)
    monkeypatch.setattr(briefing_daily, "today", lambda: next_week)
    assert reading_plan.week_start() != previous
    assert not (await client.get("/api/briefing?view=later&saved_filter=week")).json()["items"]
    assert (await client.get("/api/briefing?view=later")).json()[
        "items"
    ], "last week remains accessible for review"
