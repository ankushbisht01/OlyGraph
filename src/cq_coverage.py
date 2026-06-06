#!/usr/bin/env python3
"""Competency-question coverage harness (objective metric for the paper).

Two modes:

  expressivity (default, no data needed)
      For each CQ: (a) the SPARQL parses, and (b) every oly: term it uses is declared in the
      ontology. Coverage = fraction of CQs the ontology vocabulary can express. This is the
      meaningful metric *before* the KG is populated.

  answerability (--data FILE.ttl  or  --endpoint URL)
      Run each CQ against the populated graph; a CQ is "answered" if it returns >=1 row.

Also `--write-doc` regenerates ontology/competency-questions.md from competency_questions.py,
keeping documentation and code in sync.

Usage:
    ./.venv/bin/python src/cq_coverage.py
    ./.venv/bin/python src/cq_coverage.py --data data/rdf/olympics.ttl
    ./.venv/bin/python src/cq_coverage.py --write-doc
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

from rdflib import Graph, RDF, OWL
from rdflib.plugins.sparql import prepareQuery

sys.path.insert(0, str(Path(__file__).resolve().parent))
from competency_questions import COMPETENCY_QUESTIONS, full_query  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ONTOLOGY = ROOT / "ontology" / "olympics-ontology.ttl"
DOC = ROOT / "ontology" / "competency-questions.md"
OLY = "http://w3id.org/olympics/ontology#"
PASS, FAIL = "\033[92m✓\033[0m", "\033[91m✗\033[0m"


def declared_terms(onto: Graph) -> set[str]:
    """Local names of every class / property / named individual declared in the oly namespace."""
    terms = set()
    for s in onto.subjects():
        if str(s).startswith(OLY):
            terms.add(str(s)[len(OLY):])
    return terms


def oly_terms_used(sparql: str) -> set[str]:
    """oly:LocalName tokens and full-URI references used in a query."""
    used = set(re.findall(r"\boly:([A-Za-z][\w-]*)", sparql))
    used |= set(re.findall(re.escape(OLY) + r"([A-Za-z][\w-]*)", sparql))
    return used


def expressivity(onto: Graph) -> list[dict]:
    declared = declared_terms(onto)
    results = []
    for cq in COMPETENCY_QUESTIONS:
        q = full_query(cq)
        parse_ok, err = True, ""
        try:
            prepareQuery(q)
        except Exception as e:  # noqa: BLE001
            parse_ok, err = False, str(e).splitlines()[0]
        missing = sorted(oly_terms_used(cq["sparql"]) - declared)
        results.append({**cq, "parse_ok": parse_ok, "error": err,
                        "missing_terms": missing,
                        "expressible": parse_ok and not missing})
    return results


def answerability(data: Graph) -> list[dict]:
    results = []
    for cq in COMPETENCY_QUESTIONS:
        try:
            rows = list(data.query(full_query(cq)))
            results.append({**cq, "answered": len(rows) > 0, "n_rows": len(rows), "error": ""})
        except Exception as e:  # noqa: BLE001
            results.append({**cq, "answered": False, "n_rows": 0,
                            "error": str(e).splitlines()[0]})
    return results


def answerability_endpoint(endpoint: str) -> list[dict]:
    """Run each CQ against a live SPARQL endpoint (e.g. Fuseki) and report row counts."""
    from SPARQLWrapper import JSON, SPARQLWrapper
    results = []
    for cq in COMPETENCY_QUESTIONS:
        try:
            s = SPARQLWrapper(endpoint, agent="OlympicKG/0.1")
            s.setQuery(full_query(cq)); s.setReturnFormat(JSON)
            rows = s.query().convert()["results"]["bindings"]
            results.append({**cq, "answered": len(rows) > 0, "n_rows": len(rows), "error": ""})
        except Exception as e:  # noqa: BLE001
            results.append({**cq, "answered": False, "n_rows": 0,
                            "error": str(e).splitlines()[0]})
    return results


def _summary(results: list[dict], key: str) -> None:
    by_cat: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        by_cat[r["category"]].append(r[key])
    total = sum(r[key] for r in results)
    print(f"\n  Coverage: {total}/{len(results)} = {total/len(results)*100:.0f}%")
    for cat in ("factual", "aggregation", "multi-hop", "temporal"):
        vals = by_cat.get(cat, [])
        if vals:
            print(f"    {cat:<12} {sum(vals)}/{len(vals)}")


def write_doc(results: list[dict]) -> None:
    lines = ["# Competency Questions",
             "",
             "Generated from `src/competency_questions.py` by `src/cq_coverage.py --write-doc`.",
             "Each question the ontology must answer, with its SPARQL formalisation and current",
             "**expressivity** status (does the ontology vocabulary suffice to phrase it).",
             ""]
    cur = None
    for r in results:
        if r["category"] != cur:
            cur = r["category"]
            lines += [f"## {cur.title()}", ""]
        mark = "✅" if r["expressible"] else "❌"
        lines += [f"### {r['id']} {mark}  {r['question']}", "",
                  "```sparql", r["sparql"].strip(), "```", ""]
        if r["missing_terms"]:
            lines += [f"> Missing ontology terms: `{', '.join(r['missing_terms'])}`", ""]
    DOC.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {DOC.relative_to(ROOT)}")


def main(argv: list[str]) -> int:
    onto = Graph(); onto.parse(ONTOLOGY, format="turtle")

    data_path = None
    if "--data" in argv:
        data_path = argv[argv.index("--data") + 1]

    if "--endpoint" in argv:
        endpoint = argv[argv.index("--endpoint") + 1]
        print(f"== Answerability against endpoint {endpoint} ==")
        results = answerability_endpoint(endpoint)
        for r in results:
            print(f"  [{PASS if r['answered'] else FAIL}] {r['id']} ({r['category']}) "
                  f"{r['n_rows']} rows  {r['error']}")
        _summary(results, "answered")
        return 0

    if data_path:
        data = Graph(); data.parse(data_path, format="turtle"); data += onto
        print(f"== Answerability against {data_path} ({len(data)} triples) ==")
        results = answerability(data)
        for r in results:
            print(f"  [{PASS if r['answered'] else FAIL}] {r['id']} ({r['category']}) "
                  f"{r['n_rows']} rows  {r['error']}")
        _summary(results, "answered")
        return 0

    print("== Expressivity coverage (pre-data) ==")
    results = expressivity(onto)
    for r in results:
        extra = "" if r["expressible"] else (
            f"  missing={r['missing_terms']}" if r["missing_terms"] else f"  parse error: {r['error']}")
        print(f"  [{PASS if r['expressible'] else FAIL}] {r['id']} ({r['category']}){extra}")
    _summary(results, "expressible")

    if "--write-doc" in argv:
        write_doc(results)
    return 0 if all(r["expressible"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
