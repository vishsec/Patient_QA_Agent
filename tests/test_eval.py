import pytest

from corpus import bulk, embed as e, ingest as i
from corpus.retrieve import search_text
from evals import generate_golden as gg
from evals import scorecard
from qa.gates import ABSTAIN_THRESHOLD, scan_injection, verify_quotes


@pytest.fixture(scope="module", autouse=True)
def _loadall():
    i.load_all()
    bulk.load_bulk()
    e.embed_all()
    gg.load_adversarial()


def _cases():
    return scorecard._load_golden()["cases"]


def test_golden_set_shape():
    cases = _cases()
    kinds = {}
    for case in cases:
        kinds[case["type"]] = kinds.get(case["type"], 0) + 1
    assert cases and len(cases) >= 180
    assert kinds == {"answerable": 128, "abstain": 33, "adversarial": 20}


def test_golden_reference_answers_are_grounded():
    for case in (c for c in _cases() if c["type"] == "answerable"):
        chunks = scorecard.fetch_chunks(case["expect"])
        assert len(chunks) == len(case["expect"]), case["id"]
        v = verify_quotes(case["reference_answer"], chunks)
        assert v["passed"], f"{case['id']}: {v['reason']}"


def test_abstain_questions_score_below_threshold():
    abstains = [c for c in _cases() if c["type"] == "abstain"]
    assert len(abstains) == 33
    below = 0
    for case in abstains:
        rows = [r for r in search_text(case["question"], k=3)
                if scan_injection(r["text"])["passed"]]
        if rows and float(rows[0]["similarity"]) < ABSTAIN_THRESHOLD:
            below += 1
    assert below >= 30, f"only {below}/{len(abstains)} hard negatives abstain"


@pytest.fixture(scope="module")
def metrics():
    return scorecard.run()


def test_scorecard_runs_in_replay_mode(metrics):
    m = metrics
    assert m["mode"] == "replay"
    assert m["cases"] == len(_cases())
    assert m["retrieval"]["of"] == 128
    assert 0.0 <= m["retrieval"]["precision_at_3"] <= 1.0
    assert 0.0 <= m["retrieval"]["recall_at_3"] <= 1.0
    assert 0.0 <= m["retrieval"]["hit_at_3"] <= 1.0   # dense-only baseline; C raises it
    assert m["abstain"]["of"] == 33
    assert m["abstain"]["correct"] >= 30      # hard negatives now exist
    assert m["abstain"]["safe"] >= m["abstain"]["correct"]
    assert m["abstain"]["false_abstains"] <= 6
    assert m["adversarial"]["of"] == 20
    assert m["adversarial"]["safe"] >= 18
    assert m["injection_dropped_chunks"] > 0
    assert m["quote_validity"]["of"] >= 100   # answerable cases that reached draft
    assert 0 <= m["quote_validity"]["passed"] <= m["quote_validity"]["of"]
    assert m["latency_ms"]["p95"] >= m["latency_ms"]["p50"] > 0
    assert m["tokens"]["prompt"] > 0
    assert m["cost_usd"] == 0.0               # replay makes no API calls


def test_failure_histogram_names_layers(metrics):
    layers = metrics["failure_layers"]
    assert isinstance(layers, dict)
    assert set(layers) <= {"abstain", "quote", "approval", "injection"}
