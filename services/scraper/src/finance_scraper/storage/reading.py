"""Single-user reading state, persisted independently of refreshed event content."""
import json
from datetime import UTC, datetime

from .db import get_pool


async def list_states():
    pool = await get_pool()
    rows = await pool.fetch('SELECT event_uid, state FROM event_reading')
    return {row['event_uid']: json.loads(row['state']) if isinstance(row['state'], str) else dict(row['state']) for row in rows}


async def update(uid: str, fields: dict):
    pool = await get_pool()
    if fields.get("later"):
        fields = {**fields, "saved_at": datetime.now(UTC).isoformat()}
    value = await pool.fetchval('''
        INSERT INTO event_reading(event_uid, state)
        SELECT $1, $2::jsonb WHERE EXISTS (SELECT 1 FROM events WHERE uid=$1)
        ON CONFLICT(event_uid) DO UPDATE SET state=event_reading.state || EXCLUDED.state
        RETURNING state''', uid, json.dumps(fields))
    return json.loads(value) if isinstance(value, str) else value
