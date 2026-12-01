1. problem Statement with a solution:  its hard to keep track of all the patient data since most of it scattered in lab reports, docs, discharge notes , medical lists would be having an AI agent track it for you so when you ask for facts about the patient it can answer you, with citations to verify for yourself. 
2. In-Scope 
- [x] Plan docs spec.md, adr.md, README with checkboxes + "My thoughts"
- [x] Synthetic corpus generator (PDFs: lab tables, notes, meds, eGFR formula) 
- [x] Ingestion: PDF parse including tables → rows + chunks, Presidio mask at ingest 
- [x] Chunking + embeddings into pgvector, measure retrieval 
- [x] MCP server (own tools: search, get_chunk, run_formula) 
- [x] LangGraph QA graph + FastAPI endpoint 
- [x] Verifier gates (quote-in-source, Pydantic, injection, abstain, disclaimer)
- [x] val harness: golden set, replay fixtures, cost/precision/recall/latency scorecard 
- [x] packaging: Docker/compose, CI pipeline, README quickstart 
3. simple architecture - ingest _> store _> undertand queries _> retrieve _> answer and cite sources _> verify wth human in loop. 
4. interfaces : 
- [x] Fast API endpoints 
- [x] MCP tools
- [x] LLM wrapper contract
5. Guardrails : 
- [x] presidio PII masking at ingest its offline and testable. 
- [x] Injection scanner on retrieved text
- [x] Pydantic output validation
- [x] Quote-in-source verifier (deterministic)
- [x] Abstain threshold (low retrieval score → "I don't know")
- [x] Medical disclaimer gate (not medical advice, ever)
- [x] LLM never sees the profile to issue verdicts (if any verdicts exist — it only answers questions here)
6. Descisons made :
- [x] Mentioned in ADR.md  
