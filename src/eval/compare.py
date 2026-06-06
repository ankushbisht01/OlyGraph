#!/usr/bin/env python3
"""Compare the four QA methods on questions chosen to expose where a plain LLM fails but KG-grounded
methods succeed (precise counts, obscure bios, multi-hop, temporal).

Gold answers are computed FROM the KG via SPARQL (objective), and an LLM-judge grades each method's
free-text answer against the gold (tolerating synonyms/format). Writes paper/rag_comparison.md.

    ./.venv/bin/python -m src.eval.compare        # needs Groq key in .env + Fuseki on :3030
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag.kg import KG          # noqa: E402
from rag.llm_client import LLM  # noqa: E402
from rag.methods import METHODS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "paper" / "rag_comparison.md"
PFX = ("PREFIX oly:<http://w3id.org/olympics/ontology#> "
       "PREFIX rdfs:<http://www.w3.org/2000/01/rdf-schema#> "
       "PREFIX xsd:<http://www.w3.org/2001/XMLSchema#> ")

# question, category, gold SPARQL (first selected var of first row = gold answer).
# Deliberately long-tail: obscure athletes + niche aggregations a memorised LLM cannot know.
QUESTIONS = [
    ("What is the height in centimetres of the athlete A. G. Kruger?", "factual-obscure",
     PFX + 'SELECT ?h{?a rdfs:label "A. G. Kruger";oly:heightCm ?h}'),
    ("Which country did the athlete AJ Odumosu represent at the Olympics?", "factual-obscure",
     PFX + 'SELECT ?country{?p oly:participationAthlete ?a.?a rdfs:label "AJ Odumosu".'
           '?a oly:nationality ?c.?c rdfs:label ?country}'),
    ("In which sport did the athlete A. J. Edelman compete at the Olympics?", "multi-hop",
     PFX + 'SELECT DISTINCT ?s{?a rdfs:label "A. J. Edelman".?p oly:participationAthlete ?a;'
           'oly:participationEvent/oly:eventSport ?sp.?sp rdfs:label ?s}'),
    ("In which year did the athlete A Lamusi compete at the Olympic Games?", "temporal",
     PFX + 'SELECT DISTINCT ?y{?a rdfs:label "A Lamusi".?p oly:participationAthlete ?a;'
           'oly:participationGames/oly:year ?y}'),
    ("How many athletes did Mongolia send to the 1980 Summer Olympics?", "counting",
     PFX + 'SELECT (COUNT(DISTINCT ?a) AS ?n){?g oly:year "1980"^^xsd:gYear;oly:season oly:Summer.'
           '?p oly:participationGames ?g;oly:participationAthlete ?a;oly:participationNOC ?x.?x oly:nocCode "MGL"}'),
    ("How many silver medals did Bulgaria win at the 1972 Summer Olympics?", "aggregation",
     PFX + 'SELECT (COUNT(?p) AS ?n){?g oly:year "1972"^^xsd:gYear;oly:season oly:Summer.'
           '?p oly:participationGames ?g;oly:wonMedal oly:SilverMedal;oly:participationNOC ?x.?x oly:nocCode "BUL"}'),
    ("How many athletes competed in the men's Tug-Of-War at the 1908 Summer Olympics?", "counting",
     PFX + 'SELECT (COUNT(DISTINCT ?a) AS ?n){?g oly:year "1908"^^xsd:gYear.?p oly:participationGames ?g;'
           'oly:participationAthlete ?a;oly:participationEvent ?e.?e rdfs:label ?l.FILTER(CONTAINS(?l,"Tug"))}'),
    ("How many gold medals has Kenya won in total at the Olympic Games?", "aggregation",
     PFX + 'SELECT (COUNT(?p) AS ?n){?p oly:wonMedal oly:GoldMedal;oly:participationNOC ?x.?x oly:nocCode "KEN"}'),
]
ORDER = ["llm_only", "vector_rag", "text2sparql", "subgraph"]


def gold_answer(kg: KG, sparql: str) -> str:
    rows = kg.select(sparql)
    if not rows:
        return "(no data)"
    return str(list(rows[0].values())[0])


def _judge_text(llm: LLM, question: str, gold: str, answers: dict[str, str]) -> dict[str, bool]:
    payload = json.dumps({m: answers[m] for m in ORDER}, ensure_ascii=False)
    out = llm.complete(
        "You grade trivia answers. Allow synonyms and formatting differences (e.g. 'Soviet Union' = "
        "'USSR'; 'track and field' = 'Athletics'). Output ONLY a JSON object mapping each method "
        "name to true (correct) or false.",
        f"Question: {question}\nCorrect answer (from the knowledge graph): {gold}\n"
        f"Candidate answers: {payload}", max_tokens=200)
    try:
        verdict = json.loads(re.search(r"\{.*\}", out, re.DOTALL).group())
        return {m: bool(verdict.get(m, False)) for m in ORDER}
    except Exception:  # noqa: BLE001
        return {m: False for m in ORDER}


def grade(llm: LLM, question: str, gold: str, answers: dict[str, str]) -> dict[str, bool]:
    """Numeric gold -> exact standalone-number match (rigorous, no LLM); text gold -> LLM judge."""
    if re.fullmatch(r"-?\d+(\.\d+)?", gold.strip()):
        num = str(int(float(gold)))
        pat = re.compile(rf"(?<!\d){re.escape(num)}(?!\d)")
        return {m: bool(pat.search(answers[m])) for m in ORDER}
    return _judge_text(llm, question, gold, answers)


def main() -> int:
    llm, kg = LLM(), KG()
    print(f"[{llm!r}  endpoint={kg.endpoint}]  {len(QUESTIONS)} questions\n")
    instances = {m: METHODS[m](llm=llm, kg=kg) for m in ORDER}
    rows, score = [], {m: 0 for m in ORDER}

    for q, cat, gsparql in QUESTIONS:
        gold = gold_answer(kg, gsparql)
        answers = {}
        for m in ORDER:
            try:
                answers[m] = instances[m].answer(q)["answer"].replace("\n", " ").strip()
            except Exception as e:  # noqa: BLE001
                answers[m] = f"ERROR: {e}"
            time.sleep(1)
        verdict = grade(llm, q, gold, answers)
        for m in ORDER:
            score[m] += verdict[m]
        rows.append((q, cat, gold, answers, verdict))
        marks = "  ".join(f"{m}:{'✓' if verdict[m] else '✗'}" for m in ORDER)
        print(f"[{cat}] {q}\n  gold={gold}   {marks}")
        time.sleep(1)

    n = len(QUESTIONS)
    lines = ["# RAG method comparison on OlyGraph", "",
             f"Provider: `{llm.model}` ({llm.provider}). Gold answers computed from the KG via SPARQL; "
             "free-text answers graded by an LLM judge. Generated by `src/eval/compare.py`.", "",
             "## Accuracy (correct / %d)" % n, "",
             "| Method | Correct | Accuracy |", "|---|---|---|"]
    for m in ORDER:
        lines.append(f"| {m} | {score[m]}/{n} | {100*score[m]//n}% |")
    lines += ["", "## Per-question results", "",
              "| Question | Category | Gold | " + " | ".join(ORDER) + " |",
              "|---|---|---|" + "---|" * len(ORDER)]
    for q, cat, gold, answers, verdict in rows:
        cells = " | ".join(("✓ " if verdict[m] else "✗ ") + answers[m][:80].replace("|", "/")
                           for m in ORDER)
        lines.append(f"| {q} | {cat} | {gold} | {cells} |")
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (REPORT.with_suffix(".json")).write_text(json.dumps(
        {"provider": llm.provider, "model": llm.model, "accuracy": score,
         "results": [{"question": q, "category": c, "gold": g, "answers": a, "verdict": v}
                     for q, c, g, a, v in rows]}, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n== Accuracy ==")
    for m in ORDER:
        print(f"  {m:<12} {score[m]}/{n}")
    print(f"\nWrote {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
