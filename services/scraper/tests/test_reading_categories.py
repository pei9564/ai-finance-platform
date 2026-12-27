"""Verify legacy group migration and category membership with isolated PostgreSQL."""

import os
from datetime import UTC, datetime

import httpx
import pytest

from finance_scraper import server
from finance_scraper.storage import daily, db, tracking


@pytest.mark.asyncio
async def test_category_membership_and_manual_override(monkeypatch):
    dsn = os.getenv("TEST_PG_DSN")
    if not dsn:
        pytest.skip("requires isolated TEST_PG_DSN")
    monkeypatch.setenv("PG_DSN", dsn)
    try:
        pool = await db.get_pool()
        await pool.execute("TRUNCATE events, tracked_sources, tracking_state, reading_categories CASCADE")
        await pool.execute(
            """INSERT INTO tracked_sources(id,identity,data) VALUES(
               'legacy','legacy','{"kind":"rss","source":"news","name":"Legacy",
               "url":"https://example.com/feed","enabled":true,"group":"Existing"}')"""
        )
        await db.close_pool()
        pool = await db.get_pool()
        transport = httpx.ASGITransport(app=server.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            taxonomy = "/api/reading-categories"
            migrated = (await client.get(taxonomy)).json()["categories"]
            assert len(migrated) == 1 and migrated[0]["name"] == "Existing"
            root = migrated[0]["id"]
            child = (await client.post(taxonomy, json={"name": "Child", "parent_id": root})).json()["id"]
            other = (await client.post(taxonomy, json={"name": "Other"})).json()["id"]
            assert (await client.post(taxonomy, json={"name": "child", "parent_id": root})).status_code == 409
            assert (await client.post(taxonomy, json={"name": "Grandchild", "parent_id": child})).status_code == 409
            legacy = next(row for row in await tracking.list_sources() if row["id"] == "legacy")
            assert legacy["category_id"] == root
            source = (await client.patch("/api/tracking/legacy", json={
                "revision": legacy["revision"], "category_id": child,
            })).json()
            assert source["category_id"] == child
            now = datetime.now(UTC)
            await daily.upsert_run(now.date().isoformat(), "", [
                {"uid": "legacy-event", "title": "Old", "source": "news", "type": "Article",
                 "url": "https://example.com/old", "feed_name": "Legacy", "created_at": now.isoformat()},
                {"uid": "collected-event", "title": "New", "source": "news", "type": "Article",
                 "url": "https://example.com/new", "created_at": now.isoformat()},
            ])
            await pool.execute("INSERT INTO source_articles VALUES('legacy','collected-event')")

            async def uids(category):
                response = await client.get("/api/feeds/events", params={"category_id": category})
                assert response.status_code == 200
                return {event["uid"] for group in response.json()["groups"] for event in group["events"]}

            assert await uids(root) == await uids(child) == {"legacy-event", "collected-event"}
            assert (await client.put(taxonomy + "/events/collected-event", json={"category_id": other})).is_success
            assert await uids(root) == {"legacy-event"}
            assert await uids(other) == {"collected-event"}
            assert (await client.delete(taxonomy + "/" + other)).is_success
            assert await uids(child) == {"legacy-event", "collected-event"}
            assert (await client.delete(taxonomy + "/" + root)).is_success
            assert (await daily.get_event_by_uid("collected-event")) is not None
            assert next(row for row in await tracking.list_sources() if row["id"] == "legacy")["category_id"] is None
    finally:
        await db.close_pool()
