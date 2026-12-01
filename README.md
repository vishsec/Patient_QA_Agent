# Patient QA

RAG over a **synthetic patient chart corpus** (labs, notes, meds, eGFR formula): ask a question, get an answer with verbatim-quote citations, routed through deterministic guardrails and a human-in-the-loop approval step.

![Patient QA Architecture Diagram](misc/image.png)

> **Core Idea:** Every answer either passes five deterministic gates or it never reaches a human reviewer.

---

## Quickstart — Local

```powershell
# 1. Config (ingest reads .env automatically)
copy .env.example .env        # fill POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB

# 2. Database
docker compose up -d postgres

# 3. Dependencies
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m spacy download en_core_web_lg

# 4. Load the corpus (31 chunks) + embeddings
python -m corpus.ingest
python -m corpus.embed

# 5. Run the API
uvicorn qa.api:app --reload

# 6. Health check
curl http://localhost:8000/health        # expected: {"ok":true}
```

> **LLM Mode:** Default is `replay` (deterministic canned answers, `$0` cost — covers golden-set questions). For real Gemini answers, set `$env:LLM_MODE="live"` and `$env:GEMINI_API_KEY="..."` before starting `uvicorn`.

---

## Quickstart — Docker

```powershell
docker compose up --build -d                      # postgres + api(8000) + mcp(8080)
docker compose run --rm api python -m corpus.ingest
docker compose run --rm api python -m corpus.embed
curl http://localhost:8000/health
```

---

## Environment Configuration

| Variable | Default | Description |
| :--- | :--- | :--- |
| `POSTGRES_HOST` / `USER` / `PASSWORD` / `DB` | — | PostgreSQL + `pgvector` connection settings |
| `LLM_MODE` | `replay` | `replay` (offline cached JSON fixtures, `$0`) or `live` (Gemini API) |
| `GEMINI_API_KEY` | — | Required only when `LLM_MODE=live` |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model used for live answer generation |
| `RETRIEVER` | `local` | `local` (direct `pgvector` query) or `mcp` (remote MCP tool server) |
| `MCP_URL` | `http://localhost:8080/mcp` | Streamable-HTTP endpoint when `RETRIEVER=mcp` |

---

## API Reference & Examples

### Endpoints

| Method | Path | Body | Returns |
| :--- | :--- | :--- | :--- |
| `POST` | `/ask` | `question`, optional `thread_id` | `pending_approval` + `draft` + `citations` + `gates`; or a terminal answer (`abstained` / `failed_verification`) |
| `POST` | `/approve` | `thread_id`, `approved`, optional `edits` | `approved` / `rejected` + `answer` (disclaimer appended) + `gates` |
| `GET` | `/health` | — | `{"ok": true}` |

### `curl` Walkthrough

```powershell
# 1) Ask → pauses for human approval, returns draft + citations + gate report
curl.exe -X POST http://localhost:8000/ask `
  -H "Content-Type: application/json" `
  -d '{"question": "Why was lisinopril reduced to 5mg?"}'

# 2) Approve (use thread_id from step 1; add "edits": "..." to rewrite the draft)
curl.exe -X POST http://localhost:8000/approve `
  -H "Content-Type: application/json" `
  -d '{"thread_id": "<paste thread_id>", "approved": true}'

# 3) Or reject
curl.exe -X POST http://localhost:8000/approve `
  -H "Content-Type: application/json" `
  -d '{"thread_id": "<paste thread_id>", "approved": false}'
```

---

## MCP Tools (Port `8080`)

Start locally with `python -m mcp_server.server` or via the Docker Compose `mcp` service.

| Tool | Arguments | Purpose |
| :--- | :--- | :--- |
| `search` | `query`, `k` | Semantic vector search across patient chunks |
| `get_chunk` | `patient_id`, `week`, `kind` | Fetch a specific chart record directly |
| `run_formula` | `scr`, `age`, `sex`, `weight_kg?` | Deterministic clinical eGFR calculation |

---

## Guardrails & Verifier Gates

| Gate | Stage | Behavior |
| :--- | :--- | :--- |
| **PII masking** | Ingestion | Presidio redacts identifiers at ingest — LLM never sees raw PII |
| **Injection scan** | Pre-LLM | Regex filter drops chunks containing prompt-injection instructions |
| **Abstain check** | Pre-LLM | Top similarity `< 0.3` → returns `"I don't know"`, LLM never called |
| **Quote-in-source** | Post-LLM | Unverifiable `"..."` quotes or `[...]` citations → `failed_verification` (human never prompted) |
| **Output schema** | Terminal | Pydantic `Answer` enforces valid status enum, non-blank text, and gate audit trail |
| **Disclaimer** | Terminal | Appended deterministically to every terminal exit path |
| **Human approval** | Review | LangGraph `interrupt()` pauses execution before anything ships |

---

## Tests & Evals

```powershell
# Full test suite (requires Postgres up; LLM_MODE=replay by default)
.venv\Scripts\python.exe -m pytest tests\ -q

# Scorecard: retrieval precision/recall@3, hit@3, abstain accuracy,
# quote-gate validity, latency p50/p95, tokens + USD cost
.venv\Scripts\python.exe -m evals.scorecard

# Live Gemini run + exact token cost (records fixtures as it runs)
$env:LLM_MODE = "live"
.venv\Scripts\python.exe -m evals.scorecard --save    # also writes evals/scorecard.md
```

> **CI & Replay:** `replay` mode uses SHA-256 cached fixtures under `tests/fixtures/replay/` for deterministic, `$0` offline runs in GitHub Actions (`.github/workflows/ci.yml`).

---

## Project Layout

```text
├── corpus/        # PDF generation, parsing, Presidio PII masking, ingest, embed, retrieve
├── evals/         # golden.json benchmark set + scorecard.py harness
├── mcp_server/    # Streamable-HTTP MCP tools (search / get_chunk / run_formula)
├── misc/          # Architecture diagram assets
├── qa/            # llm wrapper · gates · schemas · graph · api · retriever
└── tests/         # Unit, graph, API, MCP, and verifier gate tests + replay fixtures
```

---

## Project Status

- [x] Spec / ADRs / README — `spec.md`, `adr.md`, this file
- [x] Synthetic corpus generator (PDFs: labs, notes, meds, formula)
- [x] Ingestion: parse → rows/chunks, Presidio PII masking at ingest
- [x] Chunking + embeddings into `pgvector`, retrieval measured
- [x] MCP server: `search`, `get_chunk`, `run_formula`
- [x] LangGraph QA graph + FastAPI endpoints
- [x] Verifier gates: quote-in-source, Pydantic, injection, abstain, disclaimer
- [x] Eval harness: golden set, replay fixtures, scorecard
- [x] Packaging: Docker/Compose, GitHub Actions CI

### Architecture Decisions
See [`adr.md`](adr.md) for detailed design trade-offs and architectural decision records.
