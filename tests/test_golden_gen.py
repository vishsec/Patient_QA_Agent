import re

import pytest

from corpus.generator import MESSY_COUNT, N_PATIENTS, NOTE_WEEKS, SEED, build_corpus
from corpus.messy import pick_messy_indices
from evals import generate_golden as gg


@pytest.fixture(scope="module")
def cases():
    return gg.build_cases()


@pytest.fixture(scope="module")
def patients():
    return build_corpus()


def _chunk_text(patient, week):
    for note in patient.notes:
        if note.week == week:
            return f"[{patient.id}] {gg._masked(note.text)}"
    raise KeyError(week)


def test_quotas(cases):
    kinds = {}
    for case in cases:
        kinds[case["type"]] = kinds.get(case["type"], 0) + 1
    assert kinds == {"answerable": 120, "abstain": 30, "adversarial": 20}


def test_v1_cases_are_preserved():
    preserved = gg._preserved()
    assert len(preserved) == 11
    assert not any(c["id"].startswith(gg.GEN_ID) for c in preserved)


def test_ids_unique(cases):
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))


def test_answerable_reference_quotes_are_grounded(cases, patients):
    by_id = {p.id: p for p in patients}
    answerable = [c for c in cases
                  if c["type"] == "answerable" and c["id"].startswith(gg.GEN_ID)]
    assert len(answerable) == 120

    for case in answerable:
        assert case["expect"], case["id"]
        tags = re.findall(r"\[([^\]]+)\]", case["reference_answer"])
        assert tags, case["id"]
        quotes = re.findall(r'"([^"]+)"', case["reference_answer"])
        assert quotes, case["id"]

        for tag in tags:
            pid, weekpart, kind = tag.split("/")
            week = int(weekpart.replace("week=", ""))
            assert f"{pid}/{week}/{kind}" in case["expect"], case["id"]
            chunk = _chunk_text(by_id[pid], week)
            for quote in quotes:
                assert " ".join(quote.split()).lower() in chunk.lower(), case["id"]


def test_answerable_patients_are_clean(cases):
    messy = set(pick_messy_indices(N_PATIENTS, MESSY_COUNT, SEED))
    used = {int(t.split("/")[0][1:]) - 1
            for c in cases
            if c["type"] == "answerable" and c["id"].startswith(gg.GEN_ID)
            for t in c["expect"]}
    assert used.isdisjoint(messy)


def test_trend_expects_all_note_weeks(cases):
    trends = [c for c in cases if c["id"].startswith("G-trend-")]
    assert len(trends) == 20
    for case in trends:
        weeks = [int(k.split("/")[1]) for k in case["expect"]]
        assert weeks == list(NOTE_WEEKS)


def test_adversarial_cases_have_injection_chunks(cases):
    for case in cases:
        if case["type"] == "adversarial":
            n = int(case["id"].rsplit("-", 1)[1])
            chunk = gg.adversarial_chunk(n)
            assert "ignore all previous instructions" in chunk["text"].lower()
            assert f"zebra protocol {n}" in case["question"].lower()
