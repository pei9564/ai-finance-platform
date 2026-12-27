from unittest.mock import Mock, call, patch

from app.services.worker import _JobProgress


def test_progress_saves_stage_changes_and_throttles_repeated_updates():
    jobs = Mock()
    reporter = _JobProgress(jobs, "id", "request", 0)
    with patch("app.services.worker.time.monotonic", side_effect=[0, 1, 2, 6, 7, 8, 9]):
        reporter.report("starting")
        reporter.report("starting", 4)
        reporter.report("starting", 5)
        reporter.report("starting", 6)
        reporter.report("starting", 7)
        reporter.report("saving")
        reporter.report("saving")
    assert jobs.update_progress.call_args_list == [
        call("id", "starting", None),
        call("id", "starting", 5),
        call("id", "starting", 7),
        call("id", "saving", None),
    ]
