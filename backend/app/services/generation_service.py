"""
services/generation_service.py — The Pipeline Orchestrator.

THIS IS THE MOST IMPORTANT FILE IN THE BACKEND.

It ties together all four pipeline stages exactly as shown in the diagram:

  ┌──────────────────────────────────────────────────────────┐
  │  1. LLaMA 3 (8B)   → extract intent from requirement     │
  │  2. ChromaDB RAG   → retrieve similar XSLT examples      │
  │  3. DeepSeek-Coder → generate XSLT code                  │
  │  4. lxml Validator → test the XSLT                       │
  │     ↑_______________retry on fail (max 3 times)___↓      │
  └──────────────────────────────────────────────────────────┘

WHY IS THIS IN A SERVICE (NOT IN THE API ENDPOINT)?
  The API endpoint's only job is to create the job and queue it.
  The actual pipeline runs here, inside a Celery worker process.
  This means:
    - FastAPI returns the job_id in < 100ms
    - The LLM pipeline runs in the background (30-120 seconds)
    - Frontend polls /jobs/{id} to see progress

DATABASE UPDATES AT EACH STAGE:
  We write to the database at every stage so the frontend can show
  real-time progress even while the job is running:

    PENDING     → job created
    PROCESSING  → pipeline started
    PROCESSING  → intent extracted (extracted_intent saved)
    PROCESSING  → RAG done (rag_snippets_used saved)
    PROCESSING  → XSLT generated (not yet validated)
    RETRYING    → validation failed, trying again (retry_count++)
    COMPLETED   → validation passed (generated_xslt saved)
    FAILED      → all retries exhausted (validation_error saved)

MAX_RETRIES = 3:
  The retry loop follows the diagram's "retry on fail" arrow.
  After 3 failed validation attempts, we mark the job FAILED
  and save the last error + best attempt XSLT so users can still
  see what was generated and understand why it failed.
"""

import json
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.job_repository import JobRepository
from app.llm.llama_client import LlamaClient
from app.llm.deepseek_client import DeepSeekClient
from app.rag.chroma_client import RAGClient
from app.validator.xslt_validator import XSLTValidator
from app.models.job import JobStatus

MAX_RETRIES = 3


class GenerationService:
    """
    Orchestrates the full 4-stage pipeline for one generation job.
    Instantiated fresh for each job run by the Celery task.
    """

    def __init__(self, db: AsyncSession):
        self.db       = db
        self.repo     = JobRepository(db)
        self.llama    = LlamaClient()        # Stage 1
        self.rag      = RAGClient()          # Stage 2
        self.deepseek = DeepSeekClient()     # Stage 3
        self.validator = XSLTValidator()     # Stage 4

    async def run_pipeline(self, job_id: UUID) -> None:
        """
        Run the full pipeline for the given job_id.
        Called by the Celery task — runs in a background worker.
        Updates the DB at every step so the frontend can poll progress.
        """

        # ── Load the job ──────────────────────────────────
        job = await self.repo.get_by_id(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found in database")

        await self.repo.update_status(job_id, JobStatus.PROCESSING)

        try:
            # ─────────────────────────────────────────────────────
            # STAGE 1: LLaMA 3 — Intent Extraction
            # Converts raw requirement text into structured JSON
            # ─────────────────────────────────────────────────────
            intent = await self.llama.extract_intent(job.requirement_text)

            # Save intent to DB so frontend can show "what LLaMA understood"
            await self.repo.update_status(
                job_id,
                JobStatus.PROCESSING,
                extracted_intent=json.dumps(intent, indent=2),
            )

            # ─────────────────────────────────────────────────────
            # STAGE 2: ChromaDB RAG — Retrieve Similar Examples
            # Build a search query from the extracted intent
            # ─────────────────────────────────────────────────────
            tx_type = job.transaction_type.value if job.transaction_type else "210"

            # Build query string from extracted intent fields
            query_parts = [
                tx_type,
                intent.get("summary", ""),
                " ".join(intent.get("source_segments", [])),
                " ".join(intent.get("target_canonical_fields", [])),
            ]
            rag_query = " ".join(filter(None, query_parts))

            rag_context = self.rag.retrieve(
                query=rag_query,
                n_results=3,
                transaction_type=tx_type,
            )

            # Count how many examples were retrieved
            snippet_count = rag_context.count("=== Retrieved Example")
            await self.repo.update_status(
                job_id,
                JobStatus.PROCESSING,
                rag_snippets_used=snippet_count,
            )

            # ─────────────────────────────────────────────────────
            # STAGES 3 + 4: DeepSeek Generate → lxml Validate
            # This loop implements the "retry on fail" arrow in the diagram
            # ─────────────────────────────────────────────────────
            validation_error = ""     # empty on first attempt
            best_xslt = ""            # track best attempt even if all fail

            for attempt in range(1, MAX_RETRIES + 1):

                # STAGE 3: DeepSeek generates XSLT
                # On retry: validation_error is included in the prompt
                xslt_code = await self.deepseek.generate_xslt(
                    intent=intent,
                    rag_context=rag_context,
                    transaction_type=tx_type,
                    validation_error=validation_error,
                )
                best_xslt = xslt_code    # save best attempt

                # STAGE 4: lxml validates the generated XSLT
                result = self.validator.validate(
                    xslt_code=xslt_code,
                    transaction_type=tx_type,
                )

                if result.passed:
                    # ── SUCCESS ───────────────────────────────────
                    await self.repo.update_status(
                        job_id,
                        JobStatus.COMPLETED,
                        generated_xslt=xslt_code,
                        validation_passed=True,
                        validation_error=None,
                    )
                    return   # exit the pipeline — job done

                # ── VALIDATION FAILED — prepare for retry ─────────
                validation_error = result.error

                if attempt < MAX_RETRIES:
                    # Increment retry count and set status to RETRYING
                    # Frontend shows "retrying (attempt 2/3)..."
                    await self.repo.increment_retry(job_id)
                    # Loop continues — DeepSeek will try again with the error

            # ── ALL RETRIES EXHAUSTED ─────────────────────────────
            # Save the best attempt XSLT so the user can see what was generated
            await self.repo.update_status(
                job_id,
                JobStatus.FAILED,
                generated_xslt=best_xslt,      # still useful even if invalid
                validation_passed=False,
                validation_error=validation_error,
            )

        except Exception as e:
            # Unexpected error — mark job failed with the exception message
            await self.repo.update_status(
                job_id,
                JobStatus.FAILED,
                validation_error=f"Pipeline error: {str(e)}",
            )
            raise
