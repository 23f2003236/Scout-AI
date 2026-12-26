# Scout AI — Autonomous Research & Workflow Agent

**Scout AI** is a production-style autonomous research and workflow agent built with **LangGraph**, **FastAPI**, **Vue 3**, **PostgreSQL / SQLite**, and **NVIDIA NIM** (`nemotron-3.5-super-vl-120b-a12b` + `nemotron-3.5-lightning-30b-a3b`).

Instead of a single-loop chatbot with tools, Scout AI models execution as a stateful, auditable graph with structured planning, dynamic tool selection, controlled error recovery, citation verification, human-in-the-loop interrupts, real-time SSE streaming, and an automated evaluation suite.

---

## Architecture

```text
+-------------------------------------------------------------------+
|                     Vue 3 Mission Control UI                      |
|  Task Composer · Live Plan · Trace Inspector · HITL · Evals View  |
+---------------------------------+---------------------------------+
                                  | REST + Server-Sent Events (SSE)
                                  v
+-------------------------------------------------------------------+
|                          FastAPI Backend                          |
|     /api/runs · /stream (SSE) · /approve · /files · /evals        |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                    LangGraph State Machine                        |
|                                                                   |
|   [Planner] ---> [Executor] <---> [Human Approval (interrupt)]    |
|                     |  ^                                          |
|                     v  | (gap recovery loop)                      |
|                  [Verifier] ---> [Synthesizer] ---> Report/Files  |
+---------------------------------+---------------------------------+
                                  |
          +-----------------------+-----------------------+
          v                                               v
+---------------------------+               +-----------------------+
|       Core Tools          |               |     Persistence       |
| - Web Search (DDG/Tavily) |               | PostgreSQL / SQLite   |
| - Web Fetch (SSRF-safe)   |               | - Agent Runs & Traces |
| - Safe AST Calculator     |               | - LangGraph Checkpts  |
| - GitHub REST API         |               | - Eval Benchmark Logs |
| - Timezone Date & Time    |               +-----------------------+
| - MD / CSV / PDF Export   |
+---------------------------+
```

---

## Key Engineering Highlights

- **Dual-Model NVIDIA NIM Routing (`core/llm.py`):** Uses `nvidia/nemotron-3.5-super-vl-120b-a12b` for planning, citation verification, and final synthesis, paired with `nvidia/nemotron-3.5-lightning-30b-a3b` for low-latency tool execution, wrapped in exponential backoff retries (`tenacity`).
- **Multi-Node LangGraph Orchestration (`agent/`):**
  - **Planner:** Decomposes open-ended tasks into 2–5 typed `PlanStep` items.
  - **Executor:** Runs dynamic tool loops with per-step budgets, latency logging, and automatic retry/alternative-source recovery.
  - **Human-in-the-Loop (`interrupt()`):** Pauses execution before saving output files (`generate_file`), persists the exact checkpoint, and resumes seamlessly once approved or rejected in the UI.
  - **Verifier:** Cross-checks gathered evidence against the task and triggers a targeted recovery step if gaps are detected.
  - **Synthesizer:** Writes a cited Markdown report grounded strictly in discovered `sources` and exports downloadable artifacts.
- **Security & Guardrails:**
  - **SSRF Protection (`tools/web_fetch.py`):** Resolves hostnames and blocks loopback, private, link-local, and metadata IPs before fetching pages.
  - **AST-Safe Calculator (`tools/calculator.py`):** Evaluates arithmetic via a strict AST whitelist (never `eval()`), with exponent bounds.
  - **Path-Traversal Protection (`tools/file_generator.py` & `api/routes.py`):** Sanitizes filenames and enforces strict `outputs/<run_id>/` directory containment.
- **Real-Time SSE Streaming (`api/runner.py`):** Streams typed node updates, tool traces, and HITL interrupt prompts live while persisting snapshots after every node.
- **Automated Evaluation Suite (`evals/`):** Benchmarks tool-selection accuracy, anti-hallucination URL citation grounding, end-to-end latency, and token consumption.

---

## Core Tools

| Tool | Purpose | Safety & Fallback |
| :--- | :--- | :--- |
| `web_search` | Search public docs, pricing, and articles | DuckDuckGo default (zero-key) + optional Tavily |
| `web_fetch` | Extract clean readable text from URLs | SSRF IP validation + `trafilatura` + token truncation |
| `calculator` | Exact arithmetic, percentages, math functions | Strict AST whitelist, exponent cap (`<= 1000`) |
| `github_lookup` | Inspect repos (`owner/repo`), issues, or search | GitHub REST API + optional `GITHUB_TOKEN` |
| `get_current_datetime` | Current time in IANA timezones + day offsets | Built-in `zoneinfo` |
| `generate_file` | Export deliverables as `.md`, `.csv`, or `.pdf` | `fpdf2` pure-Python PDF + filename sanitization |

---

## Quickstart (Local Development)

### 1. Configure Environment

```bash
git clone https://github.com/23f2003236/Scout-AI.git
cd Scout-AI
cp .env.example .env
# Edit .env and add your NVIDIA_API_KEY
```

### 2. Start the Backend (FastAPI + LangGraph)

```bash
cd backend
uv venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
uv pip install -e ".[dev]"
uvicorn scout_ai.main:app --reload --port 8000
```

> By default, Scout AI uses SQLite (`sqlite:///./scout_ai.db`) for zero-config local development. Set `DATABASE_URL=postgresql://...` in `.env` to use PostgreSQL.

### 3. Start the Frontend (Vue 3 + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## One-Command Docker Compose (PostgreSQL + Backend + Frontend)

```bash
cp .env.example .env
# Set NVIDIA_API_KEY in .env
docker compose up --build
```

- Frontend UI: `http://localhost:8080`
- FastAPI Docs: `http://localhost:8000/docs`

---

## API Reference

| Method & Path | Description |
| :--- | :--- |
| `GET /api/health` | Service status, active NIM models, database backend |
| `POST /api/runs` | Create and launch a new autonomous agent run |
| `GET /api/runs` | List recent persisted runs |
| `GET /api/runs/{run_id}` | Retrieve full plan, traces, sources, and report |
| `GET /api/runs/{run_id}/stream` | Live Server-Sent Events (SSE) execution stream |
| `POST /api/runs/{run_id}/approve` | Approve or reject a paused HITL interrupt checkpoint |
| `GET /api/runs/{run_id}/files/{filename}` | Download generated `.md`, `.csv`, or `.pdf` artifacts |
| `GET /api/evals` | Aggregate evaluation metrics and benchmark history |

---

## Testing & Evaluations

```bash
# Run linter and deterministic unit/integration tests
cd backend
ruff check src tests
pytest -v

# Run live automated benchmark evaluations (requires NVIDIA_API_KEY)
python -m scout_ai.evals.run_evals
```

---

## Project Structure

```text
Scout-AI/
├── .github/workflows/ci.yml        # Ruff, pytest, and Vite build CI
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── src/scout_ai/
│   │   ├── main.py                 # FastAPI app & lifespan
│   │   ├── core/                   # Settings, logging, NIM LLM router
│   │   ├── db/                     # SQLAlchemy models & PG/SQLite checkpointers
│   │   ├── tools/                  # Search, fetch, AST calc, GitHub, datetime, files
│   │   ├── agent/                  # State, prompts, planner, executor, HITL, verifier, graph
│   │   ├── api/                    # REST routes, SSE event bus, background runner
│   │   └── evals/                  # Benchmark tasks & evaluation runner
│   └── tests/                      # Unit, integration, and eval scoring tests
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf
│   └── src/
│       ├── App.vue                 # Mission Control workspace & run history
│       ├── composables/            # SSE stream & API client composable
│       └── components/             # PlanTracker, TraceInspector, ApprovalBanner, ReportPanel, EvalDashboard
├── docker-compose.yml
└── .env.example
```
