"""One persistent, finite reading edition per Taipei day, shared across devices."""

import asyncio
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from finance_scraper.services import briefing
from finance_scraper.storage.db import get_pool


def today():
    return datetime.now(ZoneInfo("Asia/Taipei")).date()


async def edition(sources, prefs, group=""):
    pool = await get_pool()
    day = today()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(73628105)")
        saved = await conn.fetchval("SELECT data FROM briefing_editions WHERE day=$1", day)
        data = briefing.decode(saved)
        if not data.get("cards"):
            events, limited = await briefing.candidates(connection=conn)
            cards = await asyncio.to_thread(briefing.build_briefing, events, sources, prefs)
            data = {
                "cards": [{k: v for k, v in card.items() if k != "plans"} for card in cards[:8]],
                "limited": limited,
            }
            await conn.execute(
                "INSERT INTO briefing_editions(day,data) VALUES($1,$2::jsonb) "
                "ON CONFLICT(day) DO UPDATE SET data=EXCLUDED.data",
                day,
                json.dumps(data),
            )
        await conn.execute("DELETE FROM briefing_editions WHERE day < $1", day - timedelta(days=35))
    cards = data["cards"]
    uids = list({uid for card in cards for uid in card["uids"]})
    rows = await pool.fetch(
        "SELECT e.uid,r.state FROM events e LEFT JOIN event_reading r ON r.event_uid=e.uid "
        "WHERE e.uid=ANY($1::text[])",
        uids,
    )
    states = {r["uid"]: briefing.decode(r["state"]) for r in rows}
    counts = dict(total=len(cards), read=0, later=0, skipped=0, removed=0, done=0)
    pending = []
    for card in cards:
        present = [uid for uid in card["uids"] if uid in states]
        if not present:
            counts["removed"] += 1
            continue
        # Opening a representative headline in the workbench counts as reading its group.
        if any(states[uid].get("read") for uid in present):
            counts["read"] += 1
        elif any(states[uid].get("later") for uid in present):
            counts["later"] += 1
        elif all(states[uid].get("hidden") for uid in present):
            counts["skipped"] += 1
        else:
            visible = [uid for uid in present if not states[uid].get("hidden")]
            card = {
                **card,
                "uids": visible,
                "uid": visible[0],
                "plans": [
                    dict(
                        uid=uid,
                        title=next(
                            (r["title"] for r in card["reports"] if r["uid"] == uid), card["title"]
                        ),
                        **{
                            k: states[uid].get(k)
                            for k in (
                                "note",
                                "week_of",
                                "saved_at",
                                "reviewed_at",
                                "plan_revision",
                                "read",
                                "later",
                            )
                        },
                    )
                    for uid in visible
                ],
            }
            if not group or group in card.get("groups", []):
                pending.append(card)
    counts["done"] = sum(counts[k] for k in ("read", "later", "skipped", "removed"))
    counts["complete"] = counts["total"] > 0 and counts["done"] == counts["total"]
    return pending, {"day": day.isoformat(), **counts}, data.get("limited", False)
