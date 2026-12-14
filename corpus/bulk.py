"""Scale ingest (step A): direct structured load of the generated corpus.

Bypasses the PDF roundtrip for the ~1,900 clean patients (pdfplumber on
thousands of PDFs is the v1 bottleneck). Note chunks get a patient-ID anchor
in their stored text so patient-scoped questions have a lexical handle for
BM25 (step C) instead of competing with 1,999 near-identical charts.

Rows are cached under data/bulk_cache.json keyed by the generator constants
so repeated loads (tests, re-ingests) skip the ~2 minute Presidio pass.
"""

import json
import time
from pathlib import Path

from corpus.generator import MESSY_COUNT, N_PATIENTS, SEED, VERSION, build_corpus
from corpus.ingest import SCHEMA_SQL, connect
from corpus.mask import mask_pii

CACHE = Path("data/bulk_cache.json")


def _cache_meta() -> dict:
    return {"n": N_PATIENTS, "seed": SEED, "messy": MESSY_COUNT,
            "version": VERSION}


def _rows_from_cache():
    if not CACHE.exists():
        return None
    try:
        data = json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if data.get("meta") != _cache_meta():
        return None
    return data["lab_rows"], data["med_rows"], data["note_chunks"]


def _build_rows(patients) -> tuple[list, list, list]:
    lab_rows, med_rows, note_rows = [], [], []
    for patient in patients:
        for lab in patient.labs:
            lab_rows.append([patient.id, lab.analyte, lab.value,
                             lab.unit, lab.week])
        for med in patient.meds:
            med_rows.append([patient.id, med.name, med.dose,
                             med.frequency, med.week])
        for note in patient.notes:
            note_rows.append([patient.id, note.week, "note",
                              f"[{patient.id}] {mask_pii(note.text)}"])
    return lab_rows, med_rows, note_rows


def load_bulk(patients=None) -> dict:
    started = time.perf_counter()
    rows = _rows_from_cache()
    cached = rows is not None
    if rows is None:
        patients = patients if patients is not None else build_corpus()
        rows = _build_rows(patients)
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps({
            "meta": _cache_meta(),
            "lab_rows": rows[0],
            "med_rows": rows[1],
            "note_chunks": rows[2],
        }), encoding="utf-8")
    lab_rows, med_rows, note_rows = rows

    cn = connect()
    try:
        cur = cn.cursor()
        cur.execute(SCHEMA_SQL)
        cur.execute("DELETE FROM lab_rows WHERE patient_id LIKE %s", ("S%",))
        cur.execute("DELETE FROM med_rows WHERE patient_id LIKE %s", ("S%",))
        cur.execute("DELETE FROM note_chunks WHERE patient_id LIKE %s", ("S%",))
        cur.executemany("INSERT INTO lab_rows VALUES(%s,%s,%s,%s,%s)", lab_rows)
        cur.executemany("INSERT INTO med_rows VALUES(%s,%s,%s,%s,%s)", med_rows)
        cur.executemany("INSERT INTO note_chunks VALUES(%s,%s,%s,%s)", note_rows)
        cn.commit()
        return {"lab_rows": len(lab_rows), "med_rows": len(med_rows),
                "note_chunks": len(note_rows),
                "cached": cached,
                "seconds": round(time.perf_counter() - started, 1)}
    finally:
        cn.close()


if __name__ == "__main__":
    print(load_bulk())
