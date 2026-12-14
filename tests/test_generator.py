from corpus import generator as g
from corpus.messy import PII_PHONES, pick_messy_indices

V1_DRUGS = ["Lisinopril", "Metformin", "Losartan", "Amlodipine", "HCTZ",
            "Ibuprofen", "Acetaminophen", "Cephalexin"]


def test_ids_are_seeded_and_sequential():
    patients = g.generate_patients(40, seed=g.SEED)
    assert [p.id for p in patients][:3] == ["S0001", "S0002", "S0003"]
    assert patients[-1].id == "S0040"


def test_generation_is_deterministic():
    a = g.generate_patients(20, seed=7)
    b = g.generate_patients(20, seed=7)
    assert [(p.id, p.age, p.sex) for p in a] == [(p.id, p.age, p.sex) for p in b]
    for pa, pb in zip(a, b):
        assert [n.text for n in pa.notes] == [n.text for n in pb.notes]
        assert [(l.analyte, l.value, l.week) for l in pa.labs] == \
               [(l.analyte, l.value, l.week) for l in pb.labs]


def test_longitudinal_shape():
    patient = g.generate_patients(1)[0]
    assert len({lab.week for lab in patient.labs}) == len(g.WEEKS)
    assert {note.week for note in patient.notes} == set(g.NOTE_WEEKS)
    assert all(lab.week in g.WEEKS for lab in patient.labs)


def test_drug_vocabulary_disjoint_from_v1():
    patients = g.generate_patients(64)
    drugs = {m.name for p in patients for m in p.meds}
    assert drugs.isdisjoint(V1_DRUGS), f"v1 drug leaked into scale corpus: {drugs}"


def test_messy_indices_are_stable_and_in_range():
    idx = pick_messy_indices(500, 25, g.SEED)
    assert idx == sorted(idx) and len(set(idx)) == 25
    assert all(0 <= i < 500 for i in idx)
    assert idx == pick_messy_indices(500, 25, g.SEED)


def test_messify_changes_text():
    clean = g.generate_patients(60, seed=3)
    dirty = g.build_corpus(60, seed=3, messy_count=15)
    changed = sum(
        [n.text for n in a.notes] != [n.text for n in b.notes]
        for a, b in zip(clean, dirty))
    assert changed >= 10


def test_pii_attached_to_some_patients():
    patients = g.build_corpus(200, seed=11, messy_count=5)
    texts = " ".join(n.text for p in patients for n in p.notes)
    assert any(phone in texts for phone in PII_PHONES)
