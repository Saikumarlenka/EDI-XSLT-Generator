"""
repositories/job_repository.py — Database access layer.

WHY REPOSITORIES?
  The Repository pattern separates "how we store data" from "what we do with data".

  - Services contain business logic (orchestrate the pipeline)
  - Repositories contain database queries (create, read, update)

  This means if we ever switch from PostgreSQL to MongoDB, we only
  change the repository — not the service or the API endpoints.

  Rule: repositories NEVER contain business logic.
        They only create, read, update, or delete rows.

PIPELINE USAGE:
  When a job is created   → JobRepository.create()
  Pipeline starts         → JobRepository.update_status(PROCESSING)
  LLaMA finishes          → JobRepository.update_status(PROCESSING, extracted_intent=...)
  DeepSeek finishes       → JobRepository.update_status(PROCESSING, generated_xslt=...)
  Validation fails        → JobRepository.increment_retry()
  Validation passes       → JobRepository.update_status(COMPLETED, validation_passed=True)
  All retries exhausted   → JobRepository.update_status(FAILED)
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from uuid import UUID
from typing import Optional
from datetime import datetime, timezone
import json

from app.models.job import GenerationJob, JobStatus, SchemaDocument


class JobRepository:
    """All database queries for GenerationJob."""

    def __init__(self, db: AsyncSession):
        # Receives the session from FastAPI's Depends(get_db)
        self.db = db

    async def create(self, **kwargs) -> GenerationJob:
        """
        Create a new job row and flush it to get the generated ID back.
        We flush (not commit) here — the endpoint commits after returning.
        """
        job = GenerationJob(**kwargs)
        self.db.add(job)
        await self.db.flush()          # sends INSERT, gets id back
        await self.db.refresh(job)     # reloads from DB (gets defaults)
        return job

    async def get_by_id(self, job_id: UUID) -> Optional[GenerationJob]:
        """Fetch one job by UUID. Returns None if not found."""
        result = await self.db.execute(
            select(GenerationJob).where(GenerationJob.id == job_id)
        )
        return result.scalar_one_or_none()

    async def list_all(self, limit: int = 50, offset: int = 0) -> list[GenerationJob]:
        """
        Fetch all jobs newest first.
        Used by the History page frontend.
        """
        result = await self.db.execute(
            select(GenerationJob)
            .order_by(desc(GenerationJob.created_at))
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def update_status(
        self,
        job_id: UUID,
        status: JobStatus,
        **extra_fields,
    ) -> Optional[GenerationJob]:
        """
        Update job status and any additional fields atomically.
        Used at every stage of the pipeline to record progress.

        Example:
          await repo.update_status(
              job_id, JobStatus.PROCESSING,
              extracted_intent=json.dumps(intent)
          )
        """
        job = await self.get_by_id(job_id)
        if not job:
            return None

        job.status = status
        job.updated_at = datetime.now(timezone.utc)

        # Set completed_at when the job finishes (success or failure)
        if status in (JobStatus.COMPLETED, JobStatus.FAILED):
            job.completed_at = datetime.now(timezone.utc)

        # Set any extra fields (extracted_intent, generated_xslt, etc.)
        for field, value in extra_fields.items():
            setattr(job, field, value)

        await self.db.flush()
        await self.db.refresh(job)
        return job

    async def increment_retry(self, job_id: UUID) -> Optional[GenerationJob]:
        """
        Called when lxml validation fails.
        Increments retry_count and sets status to RETRYING.
        The service then calls DeepSeek again with the error message.
        """
        job = await self.get_by_id(job_id)
        if not job:
            return None
        job.retry_count += 1
        job.status = JobStatus.RETRYING
        job.updated_at = datetime.now(timezone.utc)
        await self.db.flush()
        await self.db.refresh(job)
        return job


class SchemaRepository:
    """All database queries for SchemaDocument (knowledge base)."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, **kwargs) -> SchemaDocument:
        doc = SchemaDocument(**kwargs)
        self.db.add(doc)
        await self.db.flush()
        await self.db.refresh(doc)
        return doc

    async def list_all(self) -> list[SchemaDocument]:
        result = await self.db.execute(
            select(SchemaDocument).order_by(desc(SchemaDocument.indexed_at))
        )
        return list(result.scalars().all())

    async def get_by_id(self, doc_id: UUID) -> Optional[SchemaDocument]:
        result = await self.db.execute(
            select(SchemaDocument).where(SchemaDocument.id == doc_id)
        )
        return result.scalar_one_or_none()

    async def delete(self, doc: SchemaDocument) -> None:
        await self.db.delete(doc)
        await self.db.flush()
