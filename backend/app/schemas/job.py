"""
schemas/job.py — Pydantic models for API request/response validation.

WHY NOT USE THE ORM MODEL DIRECTLY?
  The ORM model (GenerationJob) contains internal fields the frontend
  does not need — like celery_task_id, raw database timestamps etc.
  Pydantic schemas let us control exactly what goes in and out of the API.

  Rule: ONE schema for request (what we accept), ONE schema for response
  (what we return). Never mix them.

PIPELINE MAPPING:
  GenerateRequest   → user submits requirement text → kicks off pipeline
  GenerateResponse  → we return job_id immediately (don't wait for LLM)
  JobStatusResponse → user polls this to see pipeline progress + final XSLT
  JobListItem       → lightweight version for the history table
  SchemaDocument*   → for the knowledge base / library page
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from uuid import UUID
from app.models.job import JobStatus, TransactionType


# ── What user sends to start a generation job ─────────────

class GenerateFromTextRequest(BaseModel):
    """
    User types or pastes requirement text and picks transaction type.
    min_length=10 prevents empty or trivial submissions.
    """
    requirement_text: str = Field(
        ...,
        min_length=10,
        description="Requirement text describing the EDI-to-canonical mapping needed"
    )
    transaction_type: TransactionType = Field(
        ...,
        description="Which EDI transaction: 210 (Invoice), 214 (Shipment), 990 (Response)"
    )


# ── Immediate response when job is queued ─────────────────

class GenerateResponse(BaseModel):
    """
    Returned immediately after the job is queued.
    Frontend uses job_id to start polling /jobs/{job_id}.
    """
    job_id: UUID
    status: JobStatus
    message: str

    model_config = {"from_attributes": True}


# ── Full job detail — polled until status = completed/failed ──

class JobStatusResponse(BaseModel):
    """
    Full detail of one generation job.
    Frontend polls this every 3 seconds.
    When status becomes 'completed', generated_xslt is populated.
    When status becomes 'failed', validation_error explains what went wrong.
    """
    job_id: UUID
    status: JobStatus
    transaction_type: Optional[TransactionType]

    # Pipeline stage outputs
    extracted_intent: Optional[str]          # JSON from LLaMA 3
    rag_snippets_used: Optional[int]         # count from ChromaDB
    generated_xslt: Optional[str]           # code from DeepSeek
    validation_passed: Optional[bool]        # result from lxml
    validation_error: Optional[str]          # lxml error message

    retry_count: int                          # how many DeepSeek retries

    # File info if user uploaded a doc
    requirement_filename: Optional[str]

    # Timestamps
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime]

    model_config = {"from_attributes": True}


# ── Lightweight job for history table ─────────────────────

class JobListItem(BaseModel):
    """
    Used in the /jobs list endpoint.
    Does NOT include generated_xslt (too large for a list).
    """
    job_id: UUID
    status: JobStatus
    transaction_type: Optional[TransactionType]
    requirement_filename: Optional[str]
    requirement_preview: Optional[str]   # first 100 chars of requirement text
    validation_passed: Optional[bool]
    retry_count: int
    created_at: datetime
    completed_at: Optional[datetime]

    model_config = {"from_attributes": True}


# ── Schema library (knowledge base) ───────────────────────

class SchemaDocumentResponse(BaseModel):
    """Returned when listing or uploading knowledge base documents."""
    id: UUID
    filename: str
    doc_type: str
    transaction_type: Optional[str]
    chunk_count: int
    indexed_at: datetime

    model_config = {"from_attributes": True}


# ── Health check ──────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    app: str
    environment: str
    services: dict[str, str]   # service_name -> "ok" | "unreachable"
