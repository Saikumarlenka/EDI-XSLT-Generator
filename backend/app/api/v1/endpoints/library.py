"""
api/v1/endpoints/library.py — Knowledge Base (Schema Library) Endpoints.

WHY A LIBRARY?
  The RAG stage (Stage 2) only works if ChromaDB has documents to search.
  Before you can generate good XSLT, you need to upload your:
    - Existing sample XSLTs (so DeepSeek can learn your patterns)
    - EDI schema documents (so it understands segment structures)
    - Canonical schema definitions (so it maps to the right fields)

  This file provides the endpoints for managing that library.

ENDPOINTS:

  GET  /api/v1/library
    List all indexed documents (shown in the Library page table).

  POST /api/v1/library/upload
    Upload a file to the knowledge base.
    Steps:
      1. Extract text from file
      2. Split into ~800 word chunks (chunking = better retrieval)
      3. Store chunks in ChromaDB with metadata
      4. Record the document in PostgreSQL

  DELETE /api/v1/library/{doc_id}
    Remove a document from both ChromaDB and PostgreSQL.
    We stored the ChromaDB chunk IDs in PostgreSQL for exactly this purpose.

  GET /api/v1/library/stats
    Returns how many chunks are in ChromaDB.
    Shown in the Library page header.

WHY CHUNK DOCUMENTS?
  ChromaDB retrieves by similarity.
  If you store a 10-page XSLT as one document, retrieval is coarse —
  you always get the whole file.
  If you split into 800-word chunks, retrieval is precise —
  you get the specific section (e.g., the B3 segment handler) that
  matches the current query, not the whole file.
"""

import uuid
import json
import io
from pathlib import Path

from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID

from app.core.database import get_db
from app.repositories.job_repository import SchemaRepository
from app.rag.chroma_client import RAGClient
from app.schemas.job import SchemaDocumentResponse

router = APIRouter()


@router.get("/library", response_model=list[SchemaDocumentResponse], tags=["library"])
async def list_documents(db: AsyncSession = Depends(get_db)):
    """List all documents in the knowledge base."""
    repo = SchemaRepository(db)
    docs = await repo.list_all()
    return [
        SchemaDocumentResponse(
            id=d.id,
            filename=d.filename,
            doc_type=d.doc_type,
            transaction_type=d.transaction_type,
            chunk_count=d.chunk_count,
            indexed_at=d.indexed_at,
        )
        for d in docs
    ]


@router.get("/library/stats", tags=["library"])
async def library_stats():
    """Total number of chunks indexed in ChromaDB."""
    rag = RAGClient()
    return {
        "total_chunks": rag.count(),
        "status": "ok",
    }


@router.post("/library/upload", response_model=SchemaDocumentResponse, tags=["library"])
async def upload_document(
    file: UploadFile = File(...),
    doc_type: str = Form(
        ...,
        description="Type of document: 'edi_schema', 'sample_xslt', or 'canonical'"
    ),
    transaction_type: str = Form(
        None,
        description="EDI transaction this relates to: '210', '214', '990', or leave blank for general"
    ),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a document to the knowledge base.

    doc_type options:
      'edi_schema'   — X12 EDI schema specification document
      'sample_xslt'  — An existing working XSLT mapping file
      'canonical'    — Canonical schema definition document

    The more quality sample_xslt files you upload, the better
    DeepSeek's generated XSLT will match your company's patterns.
    """
    ALLOWED_TYPES = {"edi_schema", "sample_xslt", "canonical"}
    if doc_type not in ALLOWED_TYPES:
        raise HTTPException(
            400,
            f"Invalid doc_type '{doc_type}'. Must be one of: {ALLOWED_TYPES}"
        )

    content = await file.read()
    if not content:
        raise HTTPException(400, "Uploaded file is empty.")

    # Extract text from file
    ext = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ".txt"
    text = _extract_text(content, ext)

    if len(text.strip()) < 20:
        raise HTTPException(
            400,
            "Could not extract readable text from this file. "
            "Please ensure the file is not binary-only or corrupted."
        )

    # Split into chunks for better RAG retrieval
    chunks = _chunk_text(text, chunk_size=800, overlap=100)
    if not chunks:
        raise HTTPException(400, "File produced no usable text chunks.")

    # Generate unique IDs for each chunk
    chroma_ids = [str(uuid.uuid4()) for _ in chunks]

    # Build metadata for each chunk
    # This metadata is what we filter by in RAGClient.retrieve()
    metadatas = [
        {
            "filename": file.filename,
            "doc_type": doc_type,
            "transaction_type": transaction_type or "general",
            "chunk_index": i,
            "total_chunks": len(chunks),
        }
        for i in range(len(chunks))
    ]

    # Store in ChromaDB
    rag = RAGClient()
    rag.add_documents(documents=chunks, metadatas=metadatas, ids=chroma_ids)

    # Record in PostgreSQL so we can list and delete later
    repo = SchemaRepository(db)
    doc = await repo.create(
        filename=file.filename,
        doc_type=doc_type,
        transaction_type=transaction_type,
        chunk_count=len(chunks),
        chroma_ids=json.dumps(chroma_ids),   # store as JSON so we can delete later
    )

    return SchemaDocumentResponse(
        id=doc.id,
        filename=doc.filename,
        doc_type=doc.doc_type,
        transaction_type=doc.transaction_type,
        chunk_count=doc.chunk_count,
        indexed_at=doc.indexed_at,
    )


@router.delete("/library/{doc_id}", tags=["library"])
async def delete_document(doc_id: UUID, db: AsyncSession = Depends(get_db)):
    """
    Remove a document from the knowledge base.
    Deletes chunks from ChromaDB and the record from PostgreSQL.
    """
    repo = SchemaRepository(db)
    doc = await repo.get_by_id(doc_id)

    if not doc:
        raise HTTPException(404, f"Document {doc_id} not found.")

    # Remove all chunks from ChromaDB using the stored IDs
    if doc.chroma_ids:
        ids = json.loads(doc.chroma_ids)
        RAGClient().delete_by_ids(ids)

    # Remove record from PostgreSQL
    await repo.delete(doc)

    return {"message": f"'{doc.filename}' removed from knowledge base."}


def _extract_text(content: bytes, ext: str) -> str:
    """Extract plain text from file bytes based on extension."""
    if ext == ".txt" or ext == ".xsl" or ext == ".xslt" or ext == ".xml":
        return content.decode("utf-8", errors="ignore")
    elif ext == ".docx":
        from docx import Document
        doc = Document(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    elif ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        return "\n".join(p.extract_text() or "" for p in reader.pages)
    return content.decode("utf-8", errors="ignore")


def _chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> list[str]:
    """
    Split text into overlapping word-count chunks.

    chunk_size=800: each chunk is ~800 words (~3200 characters)
    overlap=100: consecutive chunks share 100 words at boundaries
                 so context is not lost at split points

    Example: [words 0-800], [words 700-1500], [words 1400-2200], ...
    """
    words = text.split()
    chunks = []
    i = 0
    while i < len(words):
        chunk = " ".join(words[i : i + chunk_size])
        if len(chunk.strip()) > 50:   # skip tiny chunks
            chunks.append(chunk)
        i += chunk_size - overlap
    return chunks
