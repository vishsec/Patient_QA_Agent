import pytest

from corpus import bulk, embed, ingest
from corpus.generator import N_PATIENTS, NOTE_WEEKS
from corpus.messy import PII_PHONES

EXPECTED_NOTES = N_PATIENTS * len(NOTE_WEEKS)


@pytest.fixture(scope="module", autouse=True)
def _load():
    ingest.load_all()
    bulk.load_bulk()
    embed.embed_all()


def _rows(sql, params=()):
    cn = ingest.connect()
    try:
        cur = cn.cursor()
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        cn.close()


def test_counts():
    counts = bulk.load_bulk()
    assert counts["note_chunks"] == EXPECTED_NOTES
    assert counts["lab_rows"] > 0
    assert counts["med_rows"] > 0


def test_second_load_is_cached():
    assert bulk.load_bulk()["cached"] is True


def test_v1_rows_are_preserved():
    assert _rows("SELECT COUNT(*) FROM note_chunks "
                 "WHERE patient_id LIKE 'P%%'")[0][0] == 30
    assert _rows("SELECT COUNT(*) FROM note_chunks "
                 "WHERE patient_id LIKE 'S%%'")[0][0] == EXPECTED_NOTES


def test_note_chunks_are_anchored():
    rows = _rows("SELECT text FROM note_chunks WHERE patient_id = %s "
                 "AND week = %s", ("S0001", 1))
    assert rows[0][0].startswith("[S0001] ")


def test_generated_pii_is_masked():
    texts = " ".join(r[0] for r in _rows("SELECT text FROM note_chunks"))
    for phone in PII_PHONES:
        assert phone not in texts
