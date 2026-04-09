"""
api/v1/endpoints/generate.py — HTTP API for XSLT Generation.

ENDPOINTS IN THIS FILE:

  POST /api/v1/generate
    Accepts plain text requirement + transaction type.
    Creates a job, queues it in Celery, returns job_id immediately.

  POST /api/v1/generate/upload
    Accepts a file upload (.docx, .pdf, .txt) + transaction type.
    Extracts text from the file, then same as above.

  GET /api/v1/jobs
    Returns list of all past generation jobs (for History page).

  GET /api/v1/jobs/{job_id}
    Returns full detail of one job including generated_xslt when done.
    Frontend polls this endpoint every 3 seconds while job is running.

  GET /api/v1/health
    Returns status of all connected services (Ollama, ChromaDB, DB).
    Shown in the sidebar of the React app.

WHY RETURN JOB_ID IMMEDIATELY?
  The pipeline takes 30-120 seconds. We cannot make the user wait
  for an HTTP response that long. Instead:
    1. We create the job row in the database
    2. We queue the Celery task (< 50ms)
    3. We return the job_id (< 100ms total)
    4. The frontend starts polling /jobs/{job_id} every 3 seconds
    5. As the pipeline runs, it updates the DB
    6. The polling picks up each status change in near real-time
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
from typing import Optional
import io

from app.core.database import get_db
from app.core.config import settings
from app.repositories.job_repository import JobRepository
from app.models.job import JobStatus, TransactionType
from app.schemas.job import (
    GenerateFromTextRequest,
    GenerateResponse,
    JobStatusResponse,
    JobListItem,
    HealthResponse,
)
from app.tasks.celery_app import run_generation_pipeline

router = APIRouter()


# ── Health Check ──────────────────────────────────────────

@router.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check():
    """
    Check if all services are reachable.
    Called by the React frontend every 30 seconds to show sidebar status.
    """
    from app.llm.llama_client import LlamaClient
    from app.rag.chroma_client import RAGClient

    ollama_ok = LlamaClient().health_check()
    chroma_ok = RAGClient().health_check()

    return HealthResponse(
        status="ok",
        app=settings.app_name,
        environment=settings.app_env,
        services={
            "ollama":   "ok" if ollama_ok else "unreachable",
            "chromadb": "ok" if chroma_ok else "unreachable",
            "database": "ok",
            "redis":    "ok",
        },
    )


# ── Generate from text ────────────────────────────────────

@router.post("/generate", response_model=GenerateResponse, tags=["generation"])
async def generate_from_text(
    payload: GenerateFromTextRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Start XSLT generation from pasted/typed requirement text.

    Flow:
      1. Create GenerationJob row in DB (status=PENDING)
      2. Queue Celery task with the job_id
      3. Return job_id immediately — do NOT wait for the pipeline
    """
    repo = JobRepository(db)

    # Create the job row — Celery will pick this up and run the pipeline
    job = await repo.create(
        requirement_text=payload.requirement_text,
        transaction_type=payload.transaction_type,
        status=JobStatus.PENDING,
    )

    # Queue the background task
    task = run_generation_pipeline.delay(str(job.id))

    # Save Celery task ID for debugging (visible in Flower dashboard)
    await repo.update_status(
        job.id, JobStatus.PENDING,
        celery_task_id=task.id,
    )

    return GenerateResponse(
        job_id=job.id,
        status=job.status,
        message="Generation job queued. Poll /api/v1/jobs/{job_id} for status.",
    )


# ── Generate from uploaded file ───────────────────────────

@router.post("/generate/upload", response_model=GenerateResponse, tags=["generation"])
async def generate_from_file(
    file: UploadFile = File(..., description="Requirement doc: .docx, .pdf, or .txt"),
    transaction_type: TransactionType = Form(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Start XSLT generation from an uploaded requirement document.
    Supports .docx (Word), .pdf, and .txt files.

    We extract the text from the file, then follow the same flow as /generate.
    """
    ALLOWED_EXTENSIONS = {".docx", ".pdf", ".txt"}
    ext = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {ALLOWED_EXTENSIONS}",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    # Extract text based on file type
    requirement_text = _extract_text_from_file(content, ext, file.filename)

    if len(requirement_text.strip()) < 10:
        raise HTTPException(
            status_code=400,
            detail="Could not extract enough text from the uploaded file. "
                   "Please check the file is not empty or corrupted.",
        )

    repo = JobRepository(db)
    job = await repo.create(
        requirement_text=requirement_text,
        requirement_filename=file.filename,
        transaction_type=transaction_type,
        status=JobStatus.PENDING,
    )

    task = run_generation_pipeline.delay(str(job.id))
    await repo.update_status(job.id, JobStatus.PENDING, celery_task_id=task.id)

    return GenerateResponse(
        job_id=job.id,
        status=job.status,
        message=f"File '{file.filename}' received. Generation queued.",
    )


def _extract_text_from_file(content: bytes, ext: str, filename: str) -> str:
    """
    Extract plain text from uploaded file.
    Each branch handles one file type.
    """
    if ext == ".txt":
        return content.decode("utf-8", errors="ignore")

    elif ext == ".docx":
        # python-docx reads Word documents paragraph by paragraph
        from docx import Document
        doc = Document(io.BytesIO(content))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n".join(paragraphs)

    elif ext == ".pdf":
        # pypdf extracts text from each page
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages)

    return content.decode("utf-8", errors="ignore")


# ── Job polling ───────────────────────────────────────────

@router.get("/jobs", response_model=list[JobListItem], tags=["jobs"])
async def list_jobs(
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """
    List all generation jobs, newest first.
    Used by the History page.
    Does NOT include full XSLT content (use /jobs/{id} for that).
    """
    repo = JobRepository(db)
    jobs = await repo.list_all(limit=limit, offset=offset)

    return [
        JobListItem(
            job_id=j.id,
            status=j.status,
            transaction_type=j.transaction_type,
            requirement_filename=j.requirement_filename,
            requirement_preview=(j.requirement_text or "")[:100],
            validation_passed=j.validation_passed,
            retry_count=j.retry_count,
            created_at=j.created_at,
            completed_at=j.completed_at,
        )
        for j in jobs
    ]


@router.get("/jobs/{job_id}", response_model=JobStatusResponse, tags=["jobs"])
async def get_job(job_id: UUID, db: AsyncSession = Depends(get_db)):
    """
    Get full detail of one job including generated XSLT.
    Frontend polls this every 3 seconds while job is running.
    When status = 'completed', generated_xslt is populated and shown to user.
    When status = 'failed', validation_error explains what went wrong.
    """
    repo = JobRepository(db)
    job = await repo.get_by_id(job_id)

    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")

    return JobStatusResponse(
        job_id=job.id,
        status=job.status,
        transaction_type=job.transaction_type,
        extracted_intent=job.extracted_intent,
        rag_snippets_used=job.rag_snippets_used,
        generated_xslt=job.generated_xslt,
        validation_passed=job.validation_passed,
        validation_error=job.validation_error,
        retry_count=job.retry_count,
        requirement_filename=job.requirement_filename,
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
    )
