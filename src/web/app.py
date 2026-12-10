import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, Header, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.ai.gemini_rag import GeminiRAGService
from src.sync.daily_sync import DailySync, setup_logging


# =========================================================
# CONFIGURATION
# =========================================================

STATIC_DIR = Path(__file__).resolve().parent / "static"

SYNC_HOUR = int(os.getenv("SYNC_HOUR", "9"))
SYNC_MINUTE = int(os.getenv("SYNC_MINUTE", "0"))
SYNC_TIMEZONE = os.getenv("SYNC_TIMEZONE", "Asia/Ho_Chi_Minh")

# Set to "false" when a separate cron job already runs the sync.
ENABLE_SCHEDULER = os.getenv("ENABLE_SCHEDULER", "true").lower() == "true"

# Optional token to trigger a sync manually via POST /api/sync.
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN")

MAX_QUESTION_LENGTH = 1000

_sync_guard = threading.Lock()


# =========================================================
# DAILY SYNC JOB
# =========================================================

def run_sync_job():
    """
    Run one sync cycle. Skips when another one is running
    in this process (DailySync also has a file lock).
    """

    if not _sync_guard.acquire(blocking=False):
        logging.warning("Sync already running. Skipping this trigger.")
        return False

    try:
        logging.info("Scheduled sync started.")
        DailySync().run()
        logging.info("Scheduled sync finished.")
        return True

    except Exception:
        logging.exception("Scheduled sync failed.")
        return False

    finally:
        _sync_guard.release()


# =========================================================
# APP LIFECYCLE
# =========================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()

    app.state.rag = GeminiRAGService()

    scheduler = BackgroundScheduler(timezone=SYNC_TIMEZONE)
    if ENABLE_SCHEDULER:
        scheduler.add_job(
            run_sync_job,
            CronTrigger(
                hour=SYNC_HOUR,
                minute=SYNC_MINUTE,
                timezone=SYNC_TIMEZONE
            ),
            id="daily_sync",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=3600
        )

    scheduler.start()
    app.state.scheduler = scheduler

    if ENABLE_SCHEDULER:
        logging.info(
            "Scheduler started: daily sync at %02d:%02d (%s)",
            SYNC_HOUR, SYNC_MINUTE, SYNC_TIMEZONE
        )
    else:
        logging.info("In-process scheduler disabled.")

    yield

    scheduler.shutdown(wait=False)


app = FastAPI(title="OptiBot Assistant", lifespan=lifespan)


# =========================================================
# SCHEMAS
# =========================================================

class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)


# =========================================================
# ROUTES
# =========================================================

@app.get("/health")
def health():
    job = app.state.scheduler.get_job("daily_sync")

    return {
        "status": "ok",
        "next_sync": job.next_run_time.isoformat() if job else None
    }


@app.post("/api/chat")
async def chat(request: ChatRequest):
    question = request.question.strip()

    if not question:
        raise HTTPException(status_code=400, detail="Question is empty.")

    try:
        return await run_in_threadpool(app.state.rag.answer, question)

    except Exception:
        logging.exception("Chat request failed.")
        raise HTTPException(
            status_code=502,
            detail="The assistant is temporarily unavailable."
        )


@app.post("/api/sync", status_code=202)
def trigger_sync(x_admin_token: str | None = Header(default=None)):
    if not ADMIN_TOKEN or x_admin_token != ADMIN_TOKEN:
        raise HTTPException(status_code=403, detail="Forbidden.")

    if _sync_guard.locked():
        raise HTTPException(status_code=409, detail="Sync already running.")

    threading.Thread(target=run_sync_job, daemon=True).start()

    return {"status": "started"}


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
