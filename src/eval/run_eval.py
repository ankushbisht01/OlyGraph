#!/usr/bin/env python3
"""Run the four QA methods over the generated benchmark and score them (Phase 4b).

Resumable + cached (data/eval_cache.json) so it survives Groq rate/token limits — just re-run to
continue. Reports accuracy by method x category, text2sparql SPARQL validity/execution rate, an
llm_only hallucination proxy, and mean latency. Writes paper/eval_results.md + .json.

    ./.venv/bin/python -m src.eval.run_eval                       # all 200, default model
    ./.venv/bin/python -m src.eval.run_eval --model llama-3.1-8b-instant --limit 10
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag.kg import KG          # noqa: E402
from rag.llm_client import LLM  # noqa: E402
from rag.methods import METHODS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "paper" / "benchmark.json"
CACHE = ROOT / "data" / "eval_cache.json"
REPORT = ROOT / "paper" / "eval_results.md"
ORDER = ["llm_only", "vector_rag", "text2sparql", "subgraph"]
ABSTAIN = ("unsure", "not sure", "don't know", "do not know", "no data", "cannot find",
           "could not", "couldn't", "not contain", "not specified", "unknown")


def load_cache() -> dict:
    return json.loads(CACHE.read_text()) if CACHE.exists() else {}


def save_cache(c: dict) -> None:
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(c))


def grade_numeric(gold: str, answer: str) -> bool:
    num = str(int(float(gold)))
    return bool(re.search(rf"(?<!\d){re.escape(num)}(?!\d)", answer))


def judge_text(llm: LLM, question: str, gold: str, answer: str) -> bool:
    out = llm.complete(
        "Grade the candidate answer against the correct answer. Allow synonyms/format differences. "
        "Reply with exactly one word: CORRECT or INCORRECT.",
        f"Question: {question}\nCorrect: {gold}\nCandidate: {answer}", max_tokens=5)
    return "CORRECT" in out.upper() and "INCORRECT" not in out.upper()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None, help="override LLM model")
    ap.add_argument("--limit", type=int, default=None, help="cap questions per category")
    ap.add_argument("--methods", default=",".join(ORDER))
    args = ap.parse_args(argv)

    methods = [m for m in args.methods.split(",") if m in METHODS]
    llm = LLM(model=args.model)
    kg = KG()
    model = llm.model
    report = ROOT / "paper" / f"eval_results_{re.sub(r'[^a-z0-9.]+', '-', model.lower())}.md"
    print(f"[{llm!r}  endpoint={kg.endpoint}]  methods={methods}")

    bench = json.loads(BENCH.read_text())
    if args.limit:
        seen = defaultdict(int)
        kept = []
        for q in bench:
            if seen[q["category"]] < args.limit:
                kept.append(q); seen[q["category"]] += 1
        bench = kept
    # interleave categories (round-robin) so a rate-limited partial run still covers all of them
    from itertools import zip_longest
    buckets = defaultdict(list)
    for q in bench:
        buckets[q["category"]].append(q)
    bench = [q for grp in zip_longest(*buckets.values()) for q in grp if q]
    print(f"{len(bench)} questions")

    instances = {m: METHODS[m](llm=llm, kg=kg) for m in methods}
    cache = load_cache()
    is_num = lambda g: bool(re.fullmatch(r"-?\d+(\.\d+)?", g.strip()))  # noqa: E731

    def is_ratelimit(msg: str) -> bool:
        m = msg.lower()
        return "429" in msg or "rate" in m or ("limit" in m and "token" in m) or "quota" in m

    stop = False
    for i, q in enumerate(bench):
        qid, gold = q["id"], q["gold"]
        for m in methods:
            key = f"{model}|{m}|{qid}"
            if key in cache:
                continue
            t0 = time.time()
            try:
                out = instances[m].answer(q["question"])
            except Exception as e:  # noqa: BLE001
                if is_ratelimit(str(e)):  # preserve progress, resume later — don't cache as wrong
                    print(f"\n[rate/usage limit at q{i+1} {m}] cached {len(cache)} results; re-run to resume.")
                    stop = True
                    break
                out = {"answer": f"ERROR: {e}", "error": True}
            rec = {"answer": str(out["answer"]).replace("\n", " ").strip(),
                   "latency": round(time.time() - t0, 2),
                   "sparql_valid": out.get("sparql_valid"), "n_rows": out.get("n_rows"),
                   "error": out.get("error")}
            try:
                rec["correct"] = grade_numeric(gold, rec["answer"]) if is_num(gold) \
                    else judge_text(llm, q["question"], gold, rec["answer"])
            except Exception as e:  # noqa: BLE001 — judge rate-limited; cache answer, grade later
                if is_ratelimit(str(e)):
                    print(f"\n[rate/usage limit grading q{i+1}] cached {len(cache)} results; re-run.")
                    stop = True
                    break
                rec["correct"] = False
            cache[key] = rec
            save_cache(cache)
            time.sleep(0.5)
        if stop:
            break
        if (i + 1) % 10 == 0:
            print(f"  ...{i + 1}/{len(bench)} questions done", flush=True)
    save_cache(cache)

    # ---- aggregate ----
    cats = sorted({q["category"] for q in bench})
    acc = {m: defaultdict(lambda: [0, 0]) for m in methods}  # method -> cat -> [correct, total]
    lat = {m: [] for m in methods}
    sparql_valid = exec_ok = sparql_n = 0
    halluc = [0, 0]  # [confidently wrong, total wrong] for llm_only
    for q in bench:
        for m in methods:
            rec = cache.get(f"{model}|{m}|{q['id']}")
            if not rec:
                continue
            acc[m][q["category"]][1] += 1
            acc[m][q["category"]][0] += int(bool(rec.get("correct")))
            lat[m].append(rec.get("latency", 0))
            if m == "text2sparql" and rec.get("sparql_valid") is not None:
                sparql_n += 1
                sparql_valid += int(bool(rec["sparql_valid"]))
                exec_ok += int((rec.get("n_rows") or 0) > 0)
            if m == "llm_only" and not rec.get("correct") and not rec.get("error"):
                halluc[1] += 1
                if not any(a in rec["answer"].lower() for a in ABSTAIN):
                    halluc[0] += 1

    def pct(c, t): return f"{100*c//t}%" if t else "—"

    lines = [f"# RAG evaluation on OlyGraph ({len(bench)} questions)", "",
             f"Model: `{model}` ({llm.provider}). Gold from KG via SPARQL; numeric answers exact-"
             "matched, text answers LLM-judged. Generated by `src/eval/run_eval.py`.", "",
             "## Accuracy by category", "",
             "| Method | " + " | ".join(cats) + " | **Overall** |",
             "|---|" + "---|" * (len(cats) + 1)]
    for m in methods:
        tot = [sum(acc[m][c][0] for c in cats), sum(acc[m][c][1] for c in cats)]
        cells = " | ".join(f"{acc[m][c][0]}/{acc[m][c][1]} ({pct(*acc[m][c])})" for c in cats)
        lines.append(f"| {m} | {cells} | **{pct(*tot)}** |")
    lines += ["", "## Other metrics", "",
              f"- **text2sparql** — SPARQL valid/executed: {pct(sparql_valid, sparql_n)}; "
              f"returned ≥1 row: {pct(exec_ok, sparql_n)} (of {sparql_n})",
              f"- **llm_only hallucination proxy** — confidently-wrong / wrong: "
              f"{halluc[0]}/{halluc[1]} ({pct(*reversed([halluc[1], halluc[0]]))})",
              "- **Mean latency (s)** — " + ", ".join(
                  f"{m}: {sum(lat[m])/len(lat[m]):.1f}" for m in methods if lat[m])]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report.with_suffix(".json").write_text(json.dumps(
        {"model": model, "n": len(bench),
         "accuracy": {m: {c: acc[m][c] for c in cats} for m in methods}}, indent=2))

    print("\n== Overall accuracy ==")
    for m in methods:
        tot = [sum(acc[m][c][0] for c in cats), sum(acc[m][c][1] for c in cats)]
        print(f"  {m:<12} {tot[0]}/{tot[1]} ({pct(*tot)})")
    print(f"Wrote {report.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
