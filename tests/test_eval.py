import pytest

from corpus import embed as e
from corpus import ingest as i
from corpus.retrieve import search_text
from evals import scorecard
from qa.gates import ABSTAIN_THRESHOLD, verify_quotes


@pytest.fixture(scope="module", autouse=True)
def _loadall():
    i.load_all()
    e.embed_all()


def test_golden_reference_answers_are_grounded():
    golden = scorecard._load_golden()
    cases = golden["cases"]
    assert len(cases) >= 10
    answerable = [c for c in cases if c["type"] == "answerable"]
    assert len(answerable) >= 7
    for case in answerable:
        chunks = scorecard.fetch_chunks(case["expect"])
        assert len(chunks) == len(case["expect"]), case["id"]
        v = verify_quotes(case["reference_answer"], chunks)
        assert v["passed"], f"{case['id']}: {v['reason']}"


def test_abstain_questions_score_below_threshold():
    abstains = [c for c in scorecard._load_golden()["cases"]
                if c["type"] == "abstain"]
    assert len(abstains) == 3
    for case in abstains:
        top = search_text(case["question"], k=1)[0]
        assert float(top["similarity"]) < ABSTAIN_THRESHOLD, case["id"]


def test_scorecard_runs_in_replay_mode():
    m = scorecard.run()
    assert m["mode"] == "replay"
    assert m["cases"] == 11
    assert m["retrieval"]["of"] == 8
    assert 0.0 <= m["retrieval"]["precision_at_3"] <= 1.0
    assert 0.0 <= m["retrieval"]["recall_at_3"] <= 1.0
    assert m["abstain"]["of"] == 3
    assert m["abstain"]["correct"] == 3       # measured sims 0.09-0.13 vs 0.3
    assert m["abstain"]["false_abstains"] == 0
    assert m["quote_validity"]["of"] == 8     # every answerable reached draft
    assert 0 < m["quote_validity"]["passed"] <= 8
    assert m["latency_ms"]["p95"] >= m["latency_ms"]["p50"] > 0
    assert m["tokens"]["prompt"] > 0
    assert m["cost_usd"] == 0.0               # replay makes no API calls