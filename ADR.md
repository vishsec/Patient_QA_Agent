# Architecture Decision Records

### ADR 1: Synthetic PDF corpus + Presidio masking at ingest
- **Context.** Real patient data is off-limits; the demo needs realistic labs/notes/meds with PII handling.
- **Decision.** Generate PDFs (`corpus/build.py`), parse them (pdfplumber), mask PII with Presidio **at ingest time** before anything touches the DB. One patient (P002) has planted PII to prove masking works.
- **affects.** Fully offline + testable; corpus is reproducible; masked text is what the LLM ever sees.

### ADR 2: pgvector inside Postgres, no separate vector DB
- **Context.** Need similarity search over ~31 note chunks.
- **Decision.** `embedding vector(384)` column in `note_chunks`, `<=>` distance operator, one Postgres container for everything.
- **affects.** No extra service to run/operate; fine at this scale; i will swap later if corpus grows.

### ADR 3: Record/replay LLM fixtures (`LLM_MODE=replay|live`)
- **Context.** LLM calls are non-deterministic and cost money; CI must be free and stable.
- **Decision.** `qa/llm.py` hashes the prompt; in `replay` mode it serves/records JSON fixtures under `tests/fixtures/replay/`, in `live` mode it calls Gemini and records the answer as it goes.
- **affects.** Tests and the default scorecard are deterministic and $0; live answers are opt-in via `LLM_MODE=live` + `GEMINI_API_KEY`.

### ADR 4: Deterministic verifier gates before any human/LLM output ships
- **Context.** An LLM can hallucinate citations, be prompt-injected, or answer off-corpus questions confidently.
- **Decision.** Five deterministic gates in `qa/gates.py` + `qa/schemas.py`: injection scan on retrieved text → abstain if top similarity < 0.3 → quote-in-source + citation check on the draft → Pydantic `Answer` envelope → medical disclaimer appended to every terminal answer.
- **affects.** Failures are testable without an LLM; a bad draft is blocked *before* the human ever sees it.

### ADR 5: Human-in-the-loop via LangGraph interrupt
- **Context.** A clinician-facing answer should not ship unreviewed.
- **Decision.** The graph pauses at `interrupt()` with `{draft, citations}`; `/approve` resumes with `approved`/`edits`.
- **affects.** Pending → approved/rejected/edited is an explicit, checkpointed state machine; abstain/verification-fail paths end *before* the interrupt (no human time wasted).

### ADR 6: FastAPI orchestrates, MCP exposes tools
- **Context.** Same retrieval/formula logic should be usable by this app *and* by MCP clients.
- **Decision.** LangGraph + FastAPI is the product surface (`/ask`, `/approve`); `mcp_server/` runs the same `search` / `get_chunk` / `run_formula` over streamable-HTTP.
- **affects.** One retrieval implementation (`corpus.retrieve`), two transports; `RETRIEVER=mcp` lets the QA graph fetch via MCP to prove parity (test_mcp_local_graph).