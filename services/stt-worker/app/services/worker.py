"""背景 worker：單一 thread 依序處理佇列中的 job，序列化 GPU 存取。"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import threading
import time

from app.services.errors import describe_error

from app.domain.job import JobStatus
from app.infrastructure.audio_sources import YtDlpError
from app.services.job_service import JobService
from app.services.transcription import TranscriptionService

log = logging.getLogger(__name__)


@dataclass
class _JobProgress:
    jobs: JobService
    job_id: str
    request_id: str
    started: float
    stage: str = "starting"
    saved_stage: str | None = None
    saved_at: float = -10.0
    saved_progress: int = -1

    def report(self, next_stage: str, progress: int | None = None) -> None:
        now = time.monotonic()
        if next_stage != self.stage:
            log.info("event=job_stage job_id=%s request_id=%s stage=%s elapsed_seconds=%.3f",
                     self.job_id, self.request_id, next_stage, now - self.started)
            self.stage = next_stage
        # Persist every transition, otherwise at five seconds or five percentage points.
        due = progress is not None and (now - self.saved_at >= 5 or progress - self.saved_progress >= 5)
        if self.stage != self.saved_stage or due:
            self.jobs.update_progress(self.job_id, self.stage, progress)
            self.saved_stage = self.stage
            self.saved_at = now
            self.saved_progress = progress or 0


class TranscriptionWorker:
    """從 JobService 的佇列取 job，交給 TranscriptionService 處理。"""

    def __init__(self, job_service: JobService, transcription_service: TranscriptionService, *, max_job_seconds: int = 7200, observer=None):
        self._observer = observer
        self._max_job_seconds = max_job_seconds
        self._timed_out = threading.Event()
        self._jobs = job_service
        self._transcription = transcription_service
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()

    @property
    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._timed_out.is_set()

    def start(self) -> None:
        """啟動 worker thread。"""
        self._stopping.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="stt-ai-worker")
        self._thread.start()

    def stop(self) -> None:
        """通知 worker 結束並等待 thread 收尾。"""
        self._stopping.set()
        self._jobs.request_shutdown()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def _loop(self) -> None:
        log.info("worker thread started")
        while not self._stopping.is_set():
            job_id = self._jobs.dequeue()
            try:
                if job_id is None:  # 關閉訊號
                    break
                self._process(job_id)
            finally:
                self._jobs.task_done()
        log.info("worker thread stopped")

    def _process(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job is None or job.status != JobStatus.QUEUED:
            return  # 已取消或重複處理，跳過
        started = time.monotonic()
        if not self._jobs.mark_running(job_id):
            return
        request_id = job.details.get('request_id', '')
        progress = _JobProgress(self._jobs, job_id, request_id, started)
        log.info("event=job_started job_id=%s request_id=%s source_type=%s", job_id, request_id, job.type.value)
        watchdog = threading.Timer(self._max_job_seconds, self._expire, args=(progress,))
        watchdog.daemon = True
        watchdog.start()
        try:
            result = self._transcription.process(job, on_stage=progress.report)
            if self._timed_out.is_set():
                return
            watchdog.cancel()
            self._jobs.mark_done(job_id, result)
            log.info("job %s 完成 → transcript #%d", job_id, result.transcript_id)
            if job.source is not None:
                try:
                    job.source.cleanup()
                except OSError:
                    log.exception("job %s 音檔清理失敗", job_id)
        except Exception as e:
            code, message, hint = describe_error(e)
            self._jobs.mark_error(job_id, message, code=code, hint=hint)
            if self._observer:
                self._observer.alert(code, job_id=job_id)
            log.error("event=job_failed job_id=%s request_id=%s stage=%s code=%s error_type=%s",
                      job_id, request_id, progress.stage, code, type(e).__name__)
            if isinstance(e, YtDlpError):
                log.warning("event=download_failed job_id=%s request_id=%s source_host=%r exit_code=%s reason=%s",
                            job_id, request_id, e.source_host, e.exit_code, e.reason)

        finally:
            watchdog.cancel()
            elapsed = time.monotonic() - started
            final_job = self._jobs.get(job_id)
            final_status = final_job.status.value if final_job else 'deleted'
            if self._observer:
                self._observer.record_operation(final_status, elapsed)
            log.info('job_id=%s request_id=%s status=%s duration_seconds=%.3f', job_id, request_id, final_status, elapsed)

    def _expire(self, progress: _JobProgress) -> None:
        job_id, request_id = progress.job_id, progress.request_id
        try:
            if self._jobs.expire(job_id):
                log.warning("event=job_timeout job_id=%s request_id=%s stage=%s timeout_seconds=%s",
                            job_id, request_id, progress.stage, self._max_job_seconds)
                if self._observer:
                    self._observer.alert("job_timeout", job_id=job_id)
                self._timed_out.set()
                self._stopping.set()
        except Exception:
            self._timed_out.set()
            self._stopping.set()
            log.exception('job %s timeout persistence failed', job_id)
