"""
tasks/celery_app.py — Background Task Queue.

WHY CELERY + REDIS?
  The LLM pipeline takes 30-120 seconds to complete.
  HTTP requests typically timeout after 30-60 seconds.
  
  Without Celery:
    User uploads doc → FastAPI calls LLaMA → waits 60s → HTTP timeout → error
  
  With Celery:
    User uploads doc → FastAPI creates job → returns job_id in <100ms
    Meanwhile: Celery worker runs the pipeline in the background
    Frontend polls /jobs/{id} every 3 seconds to check progress

HOW IT WORKS:
  1. FastAPI endpoint calls: run_generation_pipeline.delay(job_id)
     This sends a message to Redis: "please run this task"
  2. Celery worker picks up the message from Redis
  3. Worker runs the full 4-stage pipeline
  4. Worker updates the database at each stage
  5. Frontend polling sees the status updates in real time

WORKER CONCURRENCY = 2:
  Two jobs can run simultaneously.
  More than 2 would overload RAM on a typical workstation
  since each Ollama inference loads the model into memory.
"""

from celery import Celery
import asyncio
from app.core.config import settings


# Create the Celery application
# broker: Redis receives task messages from FastAPI
# backend: Redis stores task results (we use DB for results, but Celery needs this)
celery_app = Celery(
    "xslt_generator",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,

    # Only mark task as done AFTER it completes
    # Prevents losing tasks if the worker crashes mid-run
    task_acks_late=True,

    # One task at a time per worker process
    # Prevents RAM overflow from multiple simultaneous LLM calls
    worker_prefetch_multiplier=1,

    # Keep task results for 24 hours
    result_expires=86400,
)


@celery_app.task(
    bind=True,
    name="tasks.run_generation_pipeline",
    max_retries=0,          # retries are handled INSIDE the service, not by Celery
    soft_time_limit=300,    # warn at 5 minutes
    time_limit=360,         # hard kill at 6 minutes
)
def run_generation_pipeline(self, job_id: str):
    """
    Celery task that wraps the async pipeline in a sync context.

    WHY asyncio.run()?
      Celery workers are synchronous by default.
      Our pipeline (SQLAlchemy async + Ollama) uses async/await.
      asyncio.run() creates a new event loop, runs the async pipeline,
      and blocks until it completes — bridging sync Celery and async Python.

    IMPORTANT: We open a fresh database session here (not from FastAPI).
    The API request's session is already closed by this point.
    """
    from app.core.database import AsyncSessionLocal
    from app.services.generation_service import GenerationService
    from uuid import UUID

    async def _run_async():
        async with AsyncSessionLocal() as db:
            service = GenerationService(db)
            await service.run_pipeline(UUID(job_id))

    asyncio.run(_run_async())
