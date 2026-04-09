"""
main.py — FastAPI Application Entry Point.

This is the file Uvicorn runs to start the backend server.
It creates the FastAPI app, registers all middleware, and mounts all routers.

HOW ROUTERS WORK:
  Instead of defining all endpoints in one file, we split them into
  separate router files (generate.py, library.py) and mount them here
  with a URL prefix.

  generate_router mounted at /api/v1 → endpoints available at:
    POST /api/v1/generate
    POST /api/v1/generate/upload
    GET  /api/v1/jobs
    GET  /api/v1/jobs/{id}
    GET  /api/v1/health

  library_router mounted at /api/v1 → endpoints available at:
    GET    /api/v1/library
    GET    /api/v1/library/stats
    POST   /api/v1/library/upload
    DELETE /api/v1/library/{id}

WHY /api/v1 PREFIX?
  Version prefix allows future breaking changes.
  If we need to change the API in a breaking way, we add /api/v2
  while keeping /api/v1 running for existing clients.

CORS MIDDLEWARE:
  The React dev server runs on http://localhost:5173
  FastAPI runs on http://localhost:8000
  Browsers block requests between different ports by default (CORS policy).
  The CORSMiddleware tells the browser "it is okay for localhost:5173
  to call localhost:8000".
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.core.config import settings
from app.api.v1.endpoints.generate import router as generate_router
from app.api.v1.endpoints.library import router as library_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs on startup and shutdown."""
    print(f"✓ {settings.app_name} starting [{settings.app_env}]")
    print(f"  Ollama:   {settings.ollama_base_url}")
    print(f"  ChromaDB: {settings.chroma_host}:{settings.chroma_port}")
    print(f"  Database: {settings.postgres_host}:{settings.postgres_port}")
    yield
    print("✓ Shutting down cleanly")


app = FastAPI(
    title=settings.app_name,
    description="AI-powered XSLT generation from X12 EDI requirements.\n\n"
                "Pipeline: Requirement Doc → LLaMA 3 → ChromaDB RAG → "
                "DeepSeek-Coder → lxml Validator → Generated XSLT",
    version="1.0.0",
    docs_url="/docs",        # Swagger UI at http://localhost:8000/docs
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Allow React dev server and production domain to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount all routers
app.include_router(generate_router, prefix="/api/v1")
app.include_router(library_router,  prefix="/api/v1")


@app.get("/", tags=["root"])
async def root():
    """Quick check that the server is running."""
    return {
        "app":     settings.app_name,
        "version": "1.0.0",
        "docs":    "/docs",
        "health":  "/api/v1/health",
    }
