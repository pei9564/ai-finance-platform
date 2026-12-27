"""PG optional columns may be NULL; model reconstruction must use defaults."""
from finance_scraper.domain import ImpactLevel
from finance_scraper.processing.by_day import _dict_to_event


def test_reconstruct_media_event_with_null_optional_columns():
    event = _dict_to_event({
        "source": "youtube_fin", "type": "Video", "title": "Earnings",
        "url": "https://example.com/video", "created_at": "2026-10-03T00:00:00+00:00",
        "body": "逐字稿", "body_lang": "zh", "ai_summary": None,
        "feed_name": None, "classification": None, "score": None,
        "arxiv_id": None, "impact_level": None,
    })
    assert event.score == 0
    assert event.arxiv_id == ""
    assert event.classification == "Other"
    assert event.feed_name == ""
    assert event.impact_level == ImpactLevel.LOW
    assert event.body == "逐字稿"


async def test_translation_keeps_partial_success_and_progress(monkeypatch):
    from unittest.mock import AsyncMock
    from finance_scraper.processing import by_day

    events = [{"uid": str(i), "title": "title", "body": body}
              for i, body in enumerate(["good", "bad", "unsaved"])]
    save = AsyncMock(side_effect=[True, False])
    monkeypatch.setattr(by_day.daily, "list_events_needing_translation", AsyncMock(return_value=events))
    monkeypatch.setattr(by_day.daily, "update_event_translation", save)
    monkeypatch.setattr(by_day, "_translate_text", lambda _, text, *args: None if text == "bad" else text)
    progress = {}
    result = await by_day.translate_day("2026-01-01", None, None, None, progress)
    assert result == {"total": 3, "updated": 1, "failed": 2}
    assert progress == dict(result, current="title", stage="translate", done=3)
    assert [call.args[0] for call in save.await_args_list] == ["0", "2"]


async def test_summary_skips_unchanged_and_empty(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock
    from finance_scraper.processing import by_day

    rows = [{"uid": uid, "ai_summary": "same"} for uid in ("a", "b")]
    load = AsyncMock(side_effect=[rows, []])
    save = AsyncMock(return_value=True)
    step = Mock()
    step.apply.side_effect = [SimpleNamespace(ai_summary=text, processing={"summary": {}})
                              for text in ("same", "new")]
    monkeypatch.setattr(by_day.daily, "list_events_needing_summary", load)
    monkeypatch.setattr(by_day.daily, "update_event_summary", save)
    monkeypatch.setattr(by_day, "_dict_to_event", lambda row: row)
    monkeypatch.setattr(by_day, "SummarizeStep", lambda *_: step)
    progress = {}
    args = ("2026-01-01", None, None, None, None, progress)
    assert await by_day.summarize_day(*args) == {"total": 2, "updated": 1, "failed": 1}
    save.assert_awaited_once_with("b", "new", None, provenance={"summary": {}})
    assert await by_day.summarize_day(*args) == {"total": 0, "updated": 0, "failed": 0}
    assert progress == dict(total=0, done=0, updated=0, failed=0, current=None, stage="summarize")
