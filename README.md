# XSLT Generator — AI-Powered EDI Mapping Tool

Generates XSLT stylesheets from X12 EDI requirement documents using a
fully local LLM pipeline. Zero cloud cost.

## Pipeline

```
Requirement Doc (upload)
      ↓
LLaMA 3 8B (Ollama)     ← Stage 1: extract structured intent
      ↓
ChromaDB RAG             ← Stage 2: retrieve similar XSLT examples
      ↓
DeepSeek-Coder-V2        ← Stage 3: generate XSLT code
      ↓
lxml Validator           ← Stage 4: validate + retry on failure (max 3x)
      ↓
Generated XSLT (download)
```

## Stack

| Layer       | Technology                              |
|-------------|-----------------------------------------|
| Frontend    | React + JavaScript, Vite                |
| Backend     | FastAPI (Python 3.11)                   |
| Task queue  | Celery + Redis                          |
| Database    | PostgreSQL (job history + status)       |
| Vector store| ChromaDB (RAG knowledge base)           |
| LLM server  | Ollama (LLaMA 3 8B + DeepSeek-Coder)   |
| Proxy       | Nginx (production)                      |

## Quick Start

### 1. Configure environment
```bash
cp .env.example .env
# Edit .env if you need to change any defaults
```

### 2. Start all services
```bash
cd infra
docker compose up -d
```

### 3. Pull LLM models (first time only — takes 10-20 minutes)
```bash
docker exec -it xslt_ollama ollama pull llama3:8b
docker exec -it xslt_ollama ollama pull deepseek-coder-v2:16b
```

### 4. Run database migrations (first time only)
```bash
docker exec -it xslt_backend alembic upgrade head
```

### 5. Open the app
- **Frontend:** http://localhost:5173
- **API Docs:** http://localhost:8000/docs
- **ChromaDB:** http://localhost:8001

## Using the App

### Step 1 — Build your knowledge base (Library page)
Upload your existing XSLT files, EDI schemas, and canonical schemas.
The more sample XSLTs you upload, the better the generated code matches your patterns.

### Step 2 — Generate XSLT (Generator page)
Paste requirement text or upload a .docx/.pdf requirement document.
Select the transaction type (210, 214, or 990) and click Generate.
Watch the 4-stage pipeline run in real time.

### Step 3 — Review and download
When complete, the generated XSLT is shown with syntax highlighting.
Download it as a .xslt file.

## Project Structure

```
xslt-generator/
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/   # HTTP route handlers
│   │   ├── core/               # config, database session
│   │   ├── models/             # SQLAlchemy ORM tables
│   │   ├── schemas/            # Pydantic request/response
│   │   ├── repositories/       # database queries
│   │   ├── services/           # pipeline orchestrator
│   │   ├── llm/                # LLaMA + DeepSeek clients
│   │   ├── rag/                # ChromaDB client
│   │   ├── validator/          # lxml XSLT checker
│   │   └── tasks/              # Celery background tasks
│   ├── alembic/                # database migrations
│   └── main.py                 # FastAPI entry point
├── frontend/
│   └── src/
│       ├── api/                # axios API calls
│       ├── pages/              # Generator, History, Library
│       ├── components/         # layout + UI components
│       ├── hooks/              # useJobPoller
│       ├── store/              # Zustand global state
│       └── utils/              # helpers
├── infra/
│   ├── docker-compose.yml
│   └── nginx/nginx.conf
└── data/
    ├── edi_schemas/            # place sample XML files here
    ├── sample_xslts/
    └── canonical_schemas/
```

## Adding Sample XML for Validation

Place sample EDI XML files here for Stage 4 validation:
```
data/edi_schemas/210/sample.xml
data/edi_schemas/214/sample.xml
data/edi_schemas/990/sample.xml
```

Without these files, validation still checks XML syntax and XSLT
compilation — just not the actual transform output.
