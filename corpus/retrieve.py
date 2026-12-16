from corpus.ingest import connect 
from corpus.embed import embed_texts 
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
import re


DENSE_K = 25
SPARSE_K = 25
RRF_K = 60 


from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from corpus.embed import embed_texts
from corpus.ingest import connect, ensure_tsv_column

DENSE_K = 25
SPARSE_K = 25
RRF_K = 60


STOP_WORDS = {"what", "was", "were", "the", "for", "and", "with", "from", "before", "after", "patient", "level", "levels"}

# def _build_or_tsquery(text: str) -> str:
#     tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9]+", text)]
#     filtered = [t for t in tokens if len(t) > 1 and t not in STOP_WORDS]
#     if not filtered:
#         filtered = tokens or ["empty"]
#     return " | ".join(dict.fromkeys(filtered))

def _build_or_tsquery(text: str) -> str:
    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9]+", text)]
    filtered = list(dict.fromkeys(t for t in tokens if len(t) > 1 and t not in STOP_WORDS))
    if not filtered:
        filtered = tokens or ["empty"]

    entity_ids = [t for t in filtered if re.match(r"^[a-z]+\d+$", t)]
    terms = [t for t in filtered if t not in entity_ids]

    if entity_ids and terms:
        return f"{' & '.join(entity_ids)} & ({' | '.join(terms)})"
    if entity_ids:
        return " & ".join(entity_ids)
    return " | ".join(terms)

def _extract_target_week(text: str) -> int | None:
    m = re.search(r"\bweek\s+(\d+)\b", text, re.IGNORECASE)
    if m:
        return int(m.group(1))
    if re.search(r"\bbaseline\b", text, re.IGNORECASE):
        return 1
    return None

HYBRID_RRF_SQL = """
WITH q AS (
    SELECT to_tsquery('english', %s) AS tsq
),
dense AS (
    SELECT
        patient_id,
        week,
        kind,
        text,
        1 - (embedding <=> %s::vector) AS similarity,
        ROW_NUMBER() OVER (
            ORDER BY embedding <=> %s::vector, patient_id, kind, week NULLS FIRST
        ) AS dr
    FROM note_chunks
    WHERE embedding IS NOT NULL
    ORDER BY embedding <=> %s::vector, patient_id, kind, week NULLS FIRST
    LIMIT %s
),
sparse AS (
    SELECT
        patient_id,
        week,
        kind,
        text,
        CASE
            WHEN embedding IS NOT NULL THEN 1 - (embedding <=> %s::vector)
            ELSE 0.0
        END AS similarity,
        ROW_NUMBER() OVER (
            ORDER BY ts_rank_cd(n.tsv, q.tsq) DESC,
                     n.patient_id, n.kind, n.week NULLS FIRST
        ) AS sr
    FROM note_chunks n, q
    WHERE n.tsv @@ q.tsq
    ORDER BY ts_rank_cd(n.tsv, q.tsq) DESC,
             n.patient_id, n.kind, n.week NULLS FIRST
    LIMIT %s
)
SELECT
    COALESCE(d.patient_id, s.patient_id) AS patient_id,
    COALESCE(d.week, s.week) AS week,
    COALESCE(d.kind, s.kind) AS kind,
    COALESCE(d.text, s.text) AS text,
    COALESCE(d.similarity, s.similarity) AS similarity
FROM dense d
FULL OUTER JOIN sparse s
    ON d.patient_id = s.patient_id
   AND d.kind = s.kind
   AND d.week IS NOT DISTINCT FROM s.week
ORDER BY (
    COALESCE(1.0 / (%s + d.dr), 0.0)
    + COALESCE(1.5 / (%s + s.sr), 0.0)
    + CASE WHEN %s::int IS NOT NULL AND COALESCE(d.week, s.week) = %s::int THEN 0.05 ELSE 0.0 END
) DESC,
COALESCE(d.similarity, s.similarity) DESC,
COALESCE(d.patient_id, s.patient_id),
COALESCE(d.kind, s.kind),
COALESCE(d.week, s.week) NULLS FIRST
LIMIT %s
"""

def search_text(text: str, k : int=3) -> list[dict]:
    vec = embed_texts([text])[0]
    tsq = _build_or_tsquery(text)
    cn = connect()
    target_week = _extract_target_week(text)

    try:
        register_vector(cn)
        cur = cn.cursor(row_factory=dict_row)
        ensure_tsv_column(cur)
        cur.execute(
            HYBRID_RRF_SQL,
            (
                tsq,
                vec, vec, vec, DENSE_K,
                vec, SPARSE_K,
                RRF_K, RRF_K, target_week, target_week, k,
            ),
        ) 
        return cur.fetchall()
    finally:
        cn.close()