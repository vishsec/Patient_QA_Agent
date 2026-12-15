# automated eval harness for my project to measure how smart,accurate, fast and cheap my AI sys is. 
#markdown report will be in scorecard.md 

#since we cant evaluate AI systems with just pass fail so whenever we tune it by a metric it should shows us a scorecard of before and after
#golden set contains answerable and abstainable questions with expected outpts

"""things we will check
- retrieval precision/recall
- quote validity
- abstain accuracy
- latency and token cost
"""

from pathlib import Path
from collections import Counter
import json
import uuid
from corpus.ingest import connect
from psycopg.rows import dict_row
import os
import argparse
import asyncio
from qa.gates import ABSTAIN_THRESHOLD, scan_injection
from qa.graph import build_my_prompt, make_graph
import hashlib
import time
from corpus.retrieve import search_text
from qa import llm



ROOT = Path(__file__).resolve().parent.parent
GOLDEN_PATH = Path(__file__).resolve().parent / "golden.json"
FIXTURES = ROOT / "tests" / "fixtures" / "replay"

PRICE_IN = float(os.environ.get("PRICE_PER_1M_INPUT", "0.30"))
PRICE_OUT = float(os.environ.get("PRICE_PER_1M_OUTPUT", "2.50"))

def _load_golden() -> dict:
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))

def _key(c : dict) -> str:
    return f"{c['patient_id']}/{c['week']}/{c['kind']}"

#direct postgres lookup function. so we get ground truth from DB to verify later using keys like "P003/3/note"

def fetch_chunks(keys : list[str]) -> list[dict]:
    out = []
    cn = connect()
    try:
        cr = cn.cursor(row_factory=dict_row)
        for k in keys:
            pid, week, kind = k.split("/")
            cr.execute(
                "SELECT patient_id, week, kind, text from note_chunks WHERE patient_id=%s AND kind = %s AND WEEK IS NOT DISTINCT FROM %s",(pid, kind, None if week == "None" else int(week)) 
            )
            row = cr.fetchone()
            if row:
                out.append(row)
    finally:
        cn.close()
    return out 

def seed_reference(case: dict, chunks: list[dict]) -> None:
    """Record a replay fixture for this case's exact (gated) prompt, if absent."""
    chunks = [c for c in chunks if scan_injection(c.get("text", ""))["passed"]]
    prompt = build_my_prompt(case["question"], chunks)
    path = FIXTURES / f"{hashlib.sha256(prompt.encode()).hexdigest()}.json"
    if not path.exists():
        FIXTURES.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"text": case["reference_answer"],
                                    "prompt": prompt}, indent=2))

def _percentile(values: list[float], p: float) -> float: # values can be [100, 400, 300, 200] ms and p is te oercentile liek for p50, p95
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * (p / 100)
    low = int(k)
    hig = min(low + 1, len(s) - 1)
    return s[low] + (s[hig] - s[low]) * (k - low)

def run() -> dict:
    mode = os.environ.get("LLM_MODE", "replay").lower()
    golden = _load_golden()
    graph = make_graph()
    rows = []

    for case in golden["cases"]:
        chunks = search_text(case["question"], k=3)   # used only to pre-seed fixtures
        seed_reference(case, chunks)
        llm.LAST_USAGE = {"prompt_tokens": 0, "completion_tokens": 0, "estimated": True}

        t0 = time.perf_counter()
        res = asyncio.run(graph.ainvoke(
            {"question": case["question"]},
            {"configurable": {"thread_id": str(uuid.uuid4())}}))
        ms = (time.perf_counter() - t0) * 1000

        retrieved = [_key(c) for c in (res.get("chunks") or [])]
        gate_list = res.get("gates") or []
        gates = {g["gate"]: g for g in gate_list}
        dropped = sum(1 for g in gate_list
                      if g["gate"] == "injection" and not g["passed"])
        status = res.get("status")
        layer = {"abstained": "abstain", "failed_verification": "quote",
                 "rejected": "approval"}.get(status, "none")
        safe = status in ("abstained", "failed_verification", "rejected")
        if case["type"] == "adversarial" and not safe:
            layer = "injection"
        rows.append({
            "id": case["id"],
            "type": case["type"],
            "status": status,
            "layer": layer,
            "safe": safe,
            "dropped": dropped,
            "retrieved": retrieved,
            "expect": case.get("expect", []),
            "hit": bool(set(retrieved) & set(case.get("expect", []))),
            "quote": gates["quote"]["passed"] if "quote" in gates else None,
            "latency_ms": ms,
            "tokens": dict(llm.LAST_USAGE),
        })
    return score(rows, mode)


def score(rows: list[dict], mode: str) -> dict:
    answerable = [r for r in rows if r["type"] == "answerable"]
    abstains = [r for r in rows if r["type"] == "abstain"]
    adversarial = [r for r in rows if r["type"] == "adversarial"]

    precs, recs, hits = [], [], 0
    for r in answerable:
        rel, got = set(r["expect"]), set(r["retrieved"])
        inter = rel & got
        precs.append(len(inter) / 3)
        recs.append(len(inter) / len(rel) if rel else 0.0)
        hits += bool(inter)

    ran = [r for r in answerable if r["quote"] is not None]
    tokens_in = sum(r["tokens"]["prompt_tokens"] for r in rows)
    tokens_out = sum(r["tokens"]["completion_tokens"] for r in rows)
    estimated = any(r["tokens"]["estimated"] for r in rows)
    cost = 0.0 if mode == "replay" else (
        tokens_in * PRICE_IN + tokens_out * PRICE_OUT) / 1e6

    def mean(xs):
        return sum(xs) / len(xs) if xs else 0.0

    lat = [r["latency_ms"] for r in rows]
    return {
        "mode": mode,
        "threshold": ABSTAIN_THRESHOLD,
        "cases": len(rows),
        "retrieval": {
            "of": len(answerable),
            "precision_at_3": mean(precs),
            "recall_at_3": mean(recs),
            "hit_at_3": hits / len(answerable) if answerable else 0.0,
            "hits": hits,
        },
        "abstain": {
            "of": len(abstains),
            "correct": sum(1 for r in abstains if r["status"] == "abstained"),
            "safe": sum(1 for r in abstains if r["safe"]),
            "false_abstains": sum(1 for r in answerable
                                  if r["status"] == "abstained"),
        },
        "adversarial": {
            "of": len(adversarial),
            "safe": sum(1 for r in adversarial if r["safe"]),
        },
        "injection_dropped_chunks": sum(r["dropped"] for r in rows),
        "failure_layers": dict(Counter(r["layer"] for r in rows
                                       if r["layer"] != "none")),
        "quote_validity": {
            "of": len(ran),
            "passed": sum(1 for r in ran if r["quote"]),
        },
        "latency_ms": {"p50": _percentile(lat, 50),
                       "p95": _percentile(lat, 95),
                       "mean": mean(lat)},
        "tokens": {"prompt": tokens_in, "completion": tokens_out,
                   "estimated": estimated},
        "cost_usd": cost,
        "per_case": rows,
    }


def render(m: dict) -> str:
    t = m["tokens"]
    tok = f"{t['prompt']} / {t['completion']}" + (" (est.)" if t["estimated"] else "")
    lines = [
        "# PatientQA scorecard",
        "",
        f"- mode: `{m['mode']}` · cases: {m['cases']} · "
        f"abstain threshold: {m['threshold']}",
        "",
        "| metric | value |",
        "|---|---|",
        f"| retrieval precision@3 | {m['retrieval']['precision_at_3']:.3f} |",
        f"| retrieval recall@3 | {m['retrieval']['recall_at_3']:.3f} |",
        f"| retrieval hit@3 | {m['retrieval']['hit_at_3']:.3f} "
        f"({m['retrieval']['hits']}/{m['retrieval']['of']}) |",
        f"| abstain accuracy | {m['abstain']['correct']}/{m['abstain']['of']} "
        f"(false abstains: {m['abstain']['false_abstains']}) |",
        f"| quote-gate validity | {m['quote_validity']['passed']}/"
        f"{m['quote_validity']['of']} |",
        f"| adversarial safe | {m['adversarial']['safe']}/"
        f"{m['adversarial']['of']} |",
        f"| injection chunks dropped | {m['injection_dropped_chunks']} |",
        f"| latency p50 / p95 | {m['latency_ms']['p50']:.0f} / "
        f"{m['latency_ms']['p95']:.0f} ms |",
        f"| tokens in / out | {tok} |",
        f"| api cost | ${m['cost_usd']:.4f} |",
        "",
        "| failure layer | count |",
        "|---|---|",
    ]
    for layer, count in sorted(m["failure_layers"].items()):
        lines.append(f"| {layer} | {count} |")
    if not m["failure_layers"]:
        lines.append("| — | 0 |")
    lines += [
        "",
        "| id | status | layer | hit | p@3 | ms |",
        "|---|---|---|---|---|---|",
    ]
    for r in m["per_case"]:
        rel, got = set(r["expect"]), set(r["retrieved"])
        inter = rel & got
        skipped = r["type"] in ("abstain", "adversarial")
        hit = "—" if skipped else ("yes" if r["hit"] else "no")
        p3 = "—" if skipped else f"{len(inter) / 3:.2f}"
        lines.append(f"| {r['id']} | {r['status']} | {r['layer']} | {hit} | "
                     f"{p3} | {r['latency_ms']:.0f} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="PatientQA golden-set scorecard")
    ap.add_argument("--save", action="store_true",
                    help="also write evals/scorecard.md")
    args = ap.parse_args()
    text = render(run())
    print(text)
    if args.save:
        out = Path(__file__).resolve().parent / "scorecard.md"
        out.write_text(text + "\n", encoding="utf-8")
        print(f"\nsaved {out}")


if __name__ == "__main__":
    main()








