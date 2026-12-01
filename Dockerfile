# PatientQA — one image for API, MCP server, and ingest/eval jobs
FROM python:3.11-slim

WORKDIR /app

# CPU-only torch first (sentence-transformers pulls it in; saves ~2GB)
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# NLP models needed at import time (presidio AnalyzerEngine, SentenceTransformer)
RUN python -m spacy download en_core_web_lg
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

COPY . .

EXPOSE 8000 8080
CMD ["uvicorn", "qa.api:app", "--host", "0.0.0.0", "--port", "8000"]