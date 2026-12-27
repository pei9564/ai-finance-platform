"""HTTP server — FastAPI + uvicorn，整合 asyncpg pool。

GET  /                          → 動態渲染 index.html（template + DATA_URL_PREFIX）
GET  /output/weekly/manifest.json → {dates, sources}（從 PG 動態組）
GET  /output/weekly/<date>.json → 該日報的 events JSON（從 PG 組）
GET  /api/status                → {"running": bool, "date": str|null, "error": str|null}
POST /api/run?date=...          → 背景執行 pipeline；date 省略時用今天
GET  /api/collections           → collection 與其月份列表
GET  /api/collections/{key}/{YYYY-MM} → 取該 collection 該月內容
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from datetime import date as date_t, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from finance_scraper.observability import Observability
from finance_scraper.services.briefing_api import router as briefing_router
from finance_scraper.services.feeds_api import router as feeds_router
from finance_scraper.services.library_api import router as library_router
from finance_scraper.services.responses import no_cache_json
from finance_scraper.services.config_service import effective_config
from finance_scraper.services.reading_categories_api import router as categories_router
from finance_scraper.services.tracking_api import router as tracking_router
from finance_scraper.outputs.site_generator import build_html, load_page
from finance_scraper.storage import close_pool, daily, get_pool, init_schema

logger = logging.getLogger(__name__)

observer = Observability('scraper')
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_VENV_PYTHON = PROJECT_ROOT / ".venv" / "bin" / "python"

# ── pipeline 狀態 ────────────────────────────────────────────────────────────
_run_lock = asyncio.Lock()
# progress 是 retry / pipeline 用的細節進度;retry 同 process 直接共用 dict ref,
# pipeline 透過 /tmp 檔案 IPC,讀取時合進這份。
_run_state: dict = {
    "running": False, "date": None, "mode": None, "error": None, "progress": None,
}
_monthly_lock = asyncio.Lock()
_monthly_state: dict = {"running": False, "month": None, "error": None}
_releases_lock = asyncio.Lock()
_releases_state: dict = {"running": False, "lookback": None, "error": None}
# 手動 STT — 每個 uid 一筆狀態,允許多支影片同時送 STT。
# status: "running" / "done" / "error";error 時帶 error 訊息。done 後過幾秒會被前端讀走清掉。
_transcribe_jobs: dict[str, dict] = {}
_transcribe_lock = asyncio.Lock()


# ── lifespan / app ──────────────────────────────────────────────────────────
_AUTO_PRUNE_HOURS = 6  # 每 N 小時跑一次保留期限清理
_DEFAULT_RETENTION_DAYS = 5  # 預設保留最近 N 天的事件,可由 RETENTION_DAYS env 覆蓋


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    await init_schema()
    logger.info("Finance Scraper server 啟動")
    observer.start()
    cleanup_task = asyncio.create_task(_auto_prune_loop())
    monitor_task = asyncio.create_task(_monitor_loop())
    scheduler_task = asyncio.create_task(_tracking_schedule_loop())
    from finance_scraper.services.briefing_notes import worker
    briefing_task = asyncio.create_task(worker())
    try:
        yield
    finally:
        briefing_task.cancel()
        try:
            await briefing_task
        except asyncio.CancelledError:
            pass
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass
        monitor_task.cancel()
        try:
            await monitor_task
        except asyncio.CancelledError:
            pass
        observer.stop()
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass
        await close_pool()


async def _auto_prune_loop() -> None:
    """背景任務:每 _AUTO_PRUNE_HOURS 小時清理一次超過 RETENTION_DAYS 的舊資料。

    啟動後 30 秒先跑一次(讓 init_schema 完成),之後固定間隔。
    優先保留稍後閱讀、收藏及已有處理紀錄的文章，清除過期的空白日報。
    """
    await asyncio.sleep(30)
    while True:
        try:
            days = int(os.environ.get("RETENTION_DAYS", _DEFAULT_RETENTION_DAYS))
            cutoff = date_t.today() - timedelta(days=days)
            deleted = await daily.prune_before(cutoff)
            if deleted > 0:
                logger.info(f"auto-prune:刪除 {deleted} 個 daily_runs(早於 {cutoff})")
            else:
                logger.debug(f"auto-prune:無事可刪(cutoff {cutoff})")
        except Exception as e:
            logger.exception(f"auto-prune 失敗:{e}")
        await asyncio.sleep(_AUTO_PRUNE_HOURS * 3600)


app = FastAPI(lifespan=lifespan)


observer.attach(app)


async def _monitor_loop():
    while True:
        await asyncio.sleep(60)
        observer.disk('/tmp')
        try:
            pool = await get_pool()
            await asyncio.wait_for(pool.fetchval('SELECT 1'), timeout=3)
        except Exception:
            observer.alert('database_unavailable')


@app.get('/metrics')
async def metrics():
    from fastapi.responses import Response
    return Response(observer.render({'running_pipeline': bool(_run_state.get('running')),
                                     'running_stt_submissions': sum(j.get('status') == 'running' for j in _transcribe_jobs.values()),
                                     'temporary_disk_free_bytes': observer.disk('/tmp')['free_bytes']}),
                    media_type='text/plain; version=0.0.4')


@app.get('/api/diagnostics')
async def diagnostics():
    return no_cache_json({'pipeline': _run_state, 'temporary_disk': observer.disk('/tmp'),
                           'notifications_enabled': bool(observer.webhook)})


def _schedule(coro, operation, uid=None):
    async def tracked():
        started = time.monotonic()
        try:
            await coro
        finally:
            state = _transcribe_jobs.get(uid, {}) if uid else _run_state
            failed = bool(state.get('error') or (state.get('progress') or {}).get('failed'))
            observer.record_operation('error' if failed else 'done', time.monotonic() - started)
            if failed:
                observer.alert(operation + '_failed', job_id=uid)
    return asyncio.create_task(tracked())


# ── static / data routes ────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
@app.get("/index.html", response_class=HTMLResponse)
async def index():
    return HTMLResponse(content=build_html(), headers={"Cache-Control": "no-cache"})


# ── 閱讀台─────────────────────────────────────────────
@app.get("/assets/workspace.css", include_in_schema=False)
async def workspace_styles():
    path = Path(__file__).parent / "outputs/templates/workspace.css"
    return FileResponse(path, media_type="text/css", headers={"Cache-Control": "no-cache"})


@app.get("/tracking/sources", response_class=HTMLResponse)
async def tracking_page():
    return HTMLResponse(load_page("tracking"), headers={"Cache-Control": "no-cache"})


@app.get('/tracking', response_class=HTMLResponse)
async def briefing_page():
    return HTMLResponse(load_page("briefing"), headers={"Cache-Control": "no-cache"})


# ── API routers─────────────────────────────────────────────
app.include_router(tracking_router)
app.include_router(categories_router)
app.include_router(briefing_router)

@app.get("/healthz")
async def healthz():
    """Liveness — 只證明進程還活著,不碰 DB/LLM,讓 k8s 不會因下游慢而誤殺 pod。"""
    return no_cache_json({"status": "ok"})


@app.get("/readyz")
async def readyz():
    """Readiness — ping 一次 DB(短 timeout);不通就回 503,k8s 暫時把流量移開。"""
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await asyncio.wait_for(conn.fetchval("SELECT 1"), timeout=2.0)
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "error": str(e)},
            headers={"Cache-Control": "no-cache"},
        )
    return no_cache_json({"status": "ready"})


app.include_router(feeds_router)
app.include_router(library_router)


@app.get("/api/llm-health")
async def get_llm_health():
    """快速探測 LLM gateway 是否可用 — 重跑摘要前可先按按看,確認連線。"""
    import yaml
    from dotenv import load_dotenv

    from finance_scraper.domain import AppConfig
    from finance_scraper.infrastructure import LLMGatewayClient

    load_dotenv()
    with open(PROJECT_ROOT / "config" / "repos.yaml", encoding="utf-8") as f:
        cfg = AppConfig(**yaml.safe_load(f))
    client = LLMGatewayClient(cfg.ai)
    ok = await asyncio.to_thread(client.health, 5.0)
    return no_cache_json({
        "ok": ok,
        "base_url": client.base_url,
        "model": client.model or "(auto-detect)",
    })


# ── pipeline 觸發 ────────────────────────────────────────────────────────────
@app.get("/api/status")
async def get_status():
    from finance_scraper.pipeline import progress as pipeline_progress
    async with _run_lock:
        out = dict(_run_state)
        # 若 pipeline 正在跑(subprocess),retry-style 的 in-memory progress 為空 —
        # 讀檔取得子進程寫入的進度。pipeline 結束後檔案也保留一段時間,只在 running 時合併。
        if out.get("running") and not out.get("progress"):
            file_prog = pipeline_progress.read()
            if file_prog:
                out["progress"] = file_prog
    return no_cache_json(out)


@app.get("/api/monthly-status")
async def get_monthly_status():
    async with _monthly_lock:
        return no_cache_json(dict(_monthly_state))


@app.post("/api/run")
async def run_pipeline(date: str | None = None, tracking_ids: list[str] | None = None):
    async with _run_lock:
        if _run_state["running"]:
            raise HTTPException(409, "pipeline 正在執行中")
        _run_state.update(running=True, date=date, mode="source" if tracking_ids else "full", error=None, tracking_ids=tracking_ids)
    _schedule(_spawn_pipeline(date, tracking_ids), 'collect')
    return no_cache_json({"started": True, "date": date, "mode": "full"})


@app.post("/api/transcribe-event")
async def post_transcribe_event(uid: str):
    """手動觸發單一 media 事件的 STT。背景跑,前端用 /api/transcribe-event/status?uid 輪詢。

    回 202 後直接 fire-and-forget;結果寫進 events.body 並更新 _transcribe_jobs[uid]。
    """
    if not uid:
        raise HTTPException(400, "需要 uid 參數")
    event = await daily.get_event_by_uid(uid)
    if event is None:
        raise HTTPException(404, "事件不存在")
    if not (event.get("source") or "").startswith(("youtube_", "podcast_")):
        raise HTTPException(400, "只支援 media 事件(youtube_* / podcast_*)")
    if (event.get("body") or "").strip():
        raise HTTPException(409, "已有逐字稿,如要重做請先清空 body")
    async with _transcribe_lock:
        cur = _transcribe_jobs.get(uid)
        if cur and cur.get("status") == "running":
            raise HTTPException(409, "此事件已在 STT 中")
        _transcribe_jobs[uid] = {"status": "running"}
    asyncio.create_task(_run_transcribe(
        uid, event["url"], event["title"], event.get("feed_name"),
    ))
    return no_cache_json({"uid": uid, "status": "running"})


@app.get("/api/transcribe-event/status")
async def get_transcribe_status(uid: str):
    if not uid:
        raise HTTPException(400, "需要 uid 參數")
    return no_cache_json(_transcribe_jobs.get(uid) or {"status": "idle"})


@app.post("/api/translate-day")
async def post_translate_day(
    date: str, source: str | None = None, feed_name: str | None = None,
    category_id: str | None = None,
):
    """把指定發佈日(TW)待翻譯的 events 翻成中文。source/feed_name 可選,
    不傳就跑全部 source。背景執行,前端用 /api/status 輪詢進度。"""
    if not date:
        raise HTTPException(400, "需要 date 參數")
    async with _run_lock:
        if _run_state["running"]:
            raise HTTPException(409, "pipeline 正在執行中")
        scope = "閱讀分類" if category_id else source or "all"
        if feed_name:
            scope += f"/{feed_name}"
        _run_state.update(running=True, date=date,
                          mode=f"translate:{scope}", error=None)
    _schedule(_run_translate_day(date, source, feed_name, category_id), 'translate')
    return no_cache_json({"started": True, "date": date,
                           "source": source, "feed_name": feed_name})


@app.post("/api/summarize-day")
async def post_summarize_day(
    date: str, source: str | None = None, feed_name: str | None = None,
    category_id: str | None = None,
):
    """把指定發佈日已翻譯(body_lang='zh')但無 ai_summary 的 events 補摘要。"""
    if not date:
        raise HTTPException(400, "需要 date 參數")
    async with _run_lock:
        if _run_state["running"]:
            raise HTTPException(409, "pipeline 正在執行中")
        scope = "閱讀分類" if category_id else source or "all"
        if feed_name:
            scope += f"/{feed_name}"
        _run_state.update(running=True, date=date,
                          mode=f"summarize:{scope}", error=None)
    _schedule(_run_summarize_day(date, source, feed_name, category_id), 'summarize')
    return no_cache_json({"started": True, "date": date,
                           "source": source, "feed_name": feed_name})


@app.post("/api/run-monthly")
async def post_run_monthly():
    async with _monthly_lock:
        if _monthly_state["running"]:
            raise HTTPException(409, "monthly pipeline 正在執行中")
        month = date_t.today().strftime("%Y-%m")
        _monthly_state.update(running=True, month=month, error=None)
    asyncio.create_task(_run_monthly_task())
    return no_cache_json({"started": True, "month": month})


@app.get("/api/releases-status")
async def get_releases_status():
    async with _releases_lock:
        return no_cache_json(dict(_releases_state))


@app.post("/api/run-releases")
async def post_run_releases(lookback: int = 180):
    if lookback < 1 or lookback > 3650:
        raise HTTPException(400, "lookback 必須在 1..3650")
    async with _releases_lock:
        if _releases_state["running"]:
            raise HTTPException(409, "releases pipeline 正在執行中")
        _releases_state.update(running=True, lookback=lookback, error=None)
    asyncio.create_task(_run_releases_task(lookback))
    return no_cache_json({"started": True, "lookback": lookback})


# ── helpers ─────────────────────────────────────────────────────────────────
async def _spawn_pipeline(date: str | None, tracking_ids: list[str] | None = None) -> None:
    from finance_scraper.pipeline import progress as pipeline_progress
    pipeline_progress.clear()  # 清掉前次殘留,避免 /api/status 撿到舊資料
    _run_state["progress"] = None

    env = os.environ.copy()
    env.pop('TRACKING_IDS', None)
    if tracking_ids:
        env['TRACKING_IDS'] = ','.join(tracking_ids)
    if date:
        env["RUN_DATE"] = date
    python = str(_VENV_PYTHON) if _VENV_PYTHON.exists() else sys.executable
    try:
        proc = await asyncio.create_subprocess_exec(
            python, "-m", "finance_scraper.main",
            cwd=str(PROJECT_ROOT), env=env,
        )
        rc = await proc.wait()
        async with _run_lock:
            if rc == 0:
                _run_state.update(running=False, error=None)
            else:
                _run_state.update(running=False, error=f"exit code {rc}")
    except Exception as e:
        async with _run_lock:
            _run_state.update(running=False, error=str(e))
    finally:
        pipeline_progress.clear()


async def _load_llm():
    """每次手動 endpoint 跑時即時建 LLM client — 避免長連線握死、設定變更要重啟。"""
    import yaml
    from dotenv import load_dotenv
    from finance_scraper.domain import AppConfig
    from finance_scraper.infrastructure import LLMGatewayClient
    load_dotenv()
    with open(PROJECT_ROOT / "config" / "repos.yaml", encoding="utf-8") as f:
        cfg = AppConfig(**yaml.safe_load(f))
    return LLMGatewayClient(cfg.ai), cfg


async def _run_translate_day(
    date: str, source: str | None, feed_name: str | None, category_id: str | None = None,
) -> None:
    from finance_scraper.processing.by_day import translate_day

    async def translate(llm, ai, progress):
        return await translate_day(
            date, source, feed_name, llm, progress=progress,
            delay_seconds=ai.llm_call_delay_seconds, category_id=category_id,
        )

    await _run_day_operation(translate, "翻譯", "translate-day")


async def _run_summarize_day(
    date: str, source: str | None, feed_name: str | None, category_id: str | None = None,
) -> None:
    from finance_scraper.processing.by_day import summarize_day

    async def summarize(llm, ai, progress):
        return await summarize_day(
            date, source, feed_name, llm, ai, progress=progress,
            delay_seconds=ai.llm_call_delay_seconds, category_id=category_id,
        )

    await _run_day_operation(summarize, "摘要", "summarize-day")


async def _run_day_operation(operation, label: str, log_name: str) -> None:
    progress: dict = {}
    async with _run_lock:
        _run_state["progress"] = progress
    try:
        llm, cfg = await _load_llm()
        result = await operation(llm, cfg.ai, progress)
        error = None
        if result["failed"] > 0 and result["updated"] == 0:
            error = f"{label}失敗:{result['failed']}/{result['total']}(查 server log)"
    except Exception as exc:
        logger.exception("%s 失敗", log_name)
        error = str(exc)
    async with _run_lock:
        _run_state.update(running=False, error=error)


async def _run_monthly_task() -> None:
    from finance_scraper.monthly import run_monthly
    try:
        await run_monthly()
        async with _monthly_lock:
            _monthly_state.update(running=False, error=None)
    except Exception as e:
        async with _monthly_lock:
            _monthly_state.update(running=False, error=str(e))


async def _run_transcribe(uid: str, url: str, title: str, feed_name: str | None) -> None:
    """背景跑 STT(在 thread 內阻塞輪詢),完成後寫回 events.body + body_lang。

    body_lang 依 channel.lang 設定填:中文頻道 'zh' 直接跳翻譯步驟,
    其他 'en' 走後續 translate-day 流程。
    """
    from finance_scraper.infrastructure import STTClient
    try:
        stt = STTClient()  # base_url / language 都從 env(STT_BASE_URL / STT_LANGUAGE)
        job_id = await asyncio.to_thread(stt.submit_url, url, (title or "")[:80])
        if not job_id:
            raise ValueError("STT 未回傳工作編號")
        job = await asyncio.to_thread(stt.poll, job_id)
        text = (job.text or "").strip() if job else None
        if not text:
            _transcribe_jobs[uid] = {"status": "error", "error": "STT 無回應或失敗"}
            return
        body_lang = await _resolve_channel_lang(feed_name) if feed_name else "en"
        ok = await daily.update_event_body(uid, text, body_lang=body_lang, job_id=job_id)
        if not ok:
            _transcribe_jobs[uid] = {"status": "error", "error": "寫入 DB 失敗(uid 不存在?)"}
            return
        _transcribe_jobs[uid] = {"status": "done", "length": len(text)}
        logger.info(f"手動 STT 完成 uid={uid} ({len(text)} 字, body_lang={body_lang})")
    except Exception as e:
        logger.exception("手動 STT 失敗")
        _transcribe_jobs[uid] = {"status": "error", "error": str(e)}


async def _resolve_channel_lang(feed_name: str) -> str:
    """Resolve current or renamed subscriptions, including paused sources."""
    from finance_scraper.storage import tracking
    try:
        await effective_config(PROJECT_ROOT / 'config/repos.yaml')
        for row in await tracking.list_sources():
            if feed_name == row['name'] or feed_name in row.get('metadata', {}).get('aliases', []):
                return row['lang']
    except Exception:
        logger.warning('讀取來源語言失敗，使用英文預設')
    return 'en'


async def _run_releases_task(lookback: int) -> None:
    from finance_scraper.releases import run_releases
    try:
        await run_releases(lookback_days=lookback)
        async with _releases_lock:
            _releases_state.update(running=False, error=None)
    except Exception as e:
        async with _releases_lock:
            _releases_state.update(running=False, error=str(e))


def cli() -> None:
    """python -m finance_scraper.server → 用 uvicorn 起服務。"""
    import uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("finance_scraper.server:app", host="0.0.0.0", port=port, log_level="info")


async def _tracking_schedule_loop():
    """Persistent per-source due times; PostgreSQL serializes collection across instances."""
    from datetime import UTC, datetime

    from finance_scraper.storage import tracking
    await asyncio.sleep(60)
    while True:
        if os.environ.get('TRACKING_SCHEDULER_ENABLED', '0') != '0' and not _run_state['running']:
            try:
                await effective_config(PROJECT_ROOT / 'config/repos.yaml')
                rows = await tracking.list_sources()
                due = tracking.due_sources(rows, datetime.now(UTC))
                if due:
                    await run_pipeline(tracking_ids=[r['id'] for r in due])
            except HTTPException:
                pass
            except Exception:
                logger.exception('自動收集排程失敗')
        await asyncio.sleep(60)


if __name__ == "__main__":
    cli()
