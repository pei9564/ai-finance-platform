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
