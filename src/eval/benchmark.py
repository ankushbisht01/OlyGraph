#!/usr/bin/env python3
"""Generate a reproducible QA benchmark FROM the OlyGraph KG (gold answers via SPARQL).

50 questions per category by default (factual, aggregation, multi-hop, temporal), sampled with a
fixed seed. Athlete-based questions are filtered to globally-unique labels so they are unambiguous.
Writes paper/benchmark.json.

    ./.venv/bin/python -m src.eval.benchmark --per-category 50
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag.kg import KG  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "paper" / "benchmark.json"
PFX = ("PREFIX oly:<http://w3id.org/olympics/ontology#> "
       "PREFIX rdfs:<http://www.w3.org/2000/01/rdf-schema#> "
       "PREFIX xsd:<http://www.w3.org/2001/XMLSchema#> ")


def _lit(n: str) -> str:
    """Escape a string for a SPARQL double-quoted literal."""
    n = n.replace("\\", "\\\\").replace('"', '\\"')
    return '"' + n.replace("\n", " ").replace("\r", " ").replace("\t", " ") + '"'


def unique_names(kg: KG, names: list[str]) -> set[str]:
    """Subset of names that label exactly one athlete (unambiguous)."""
    keep = set()
    for i in range(0, len(names), 60):
        vals = " ".join(_lit(n) for n in names[i:i + 60])
        q = PFX + f'SELECT ?name (COUNT(?a) AS ?c) WHERE {{ VALUES ?name {{ {vals} }} ' \
                  '?a a oly:Athlete; rdfs:label ?name } GROUP BY ?name'
        for r in kg.select(q):
            if r["c"] == "1":
                keep.add(r["name"])
    return keep


def athlete_pool(kg: KG, extra: str, fields: str) -> list[dict]:
    q = PFX + f"SELECT DISTINCT ?name {fields} WHERE {{ ?a a oly:Athlete; rdfs:label ?name . " \
              f"{extra} }} LIMIT 4000"
    return kg.select(q)


def gen(kg: KG, per: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    items: list[dict] = []

    def add(cat, tmpl, rows, qfn, gold_key, n):
        rng.shuffle(rows)
        # unique-name filter for athlete questions
        if any("name" in r for r in rows[:1]):
            uniq = unique_names(kg, [r["name"] for r in rows[:max(n * 3, 150)]])
            rows = [r for r in rows if r.get("name") in uniq]
        picked = rows[:n]
        for r in picked:
            items.append({"category": cat, "template": tmpl,
                          "question": qfn(r), "gold": r[gold_key]})

    half = per // 2
    # ---- factual: athlete attribute lookups ----
    add("factual", "athlete_height",
        athlete_pool(kg, "?a oly:heightCm ?h . FILTER NOT EXISTS{?a (^oly:participationAthlete)/oly:wonMedal ?m}",
                     "?h"),
        lambda r: f"What is the height in centimetres of the Olympic athlete {r['name']}?", "h", half)
    add("factual", "athlete_country",
        athlete_pool(kg, "?a oly:nationality ?c . ?c rdfs:label ?country", "?country"),
        lambda r: f"Which country did the Olympic athlete {r['name']} represent?", "country", per - half)

    # ---- aggregation: counts of medals ----
    medal_rows = kg.select(PFX + 'SELECT ?country (COUNT(?p) AS ?n) WHERE { ?p oly:wonMedal oly:GoldMedal ; '
                                 'oly:participationNOC ?x . ?x rdfs:label ?country } GROUP BY ?country ?x '
                                 'HAVING(COUNT(?p) >= 3) LIMIT 400')
    add("aggregation", "country_total_golds", medal_rows,
        lambda r: f"How many Olympic gold medals has {r['country']} won in total?", "n", half)
    tot_rows = kg.select(PFX + 'SELECT ?country (COUNT(?p) AS ?n) WHERE { ?p oly:wonMedal ?m ; '
                               'oly:participationNOC ?x . ?x rdfs:label ?country } GROUP BY ?country ?x '
                               'HAVING(COUNT(?p) >= 5) LIMIT 400')
    add("aggregation", "country_total_medals", tot_rows,
        lambda r: f"How many Olympic medals (of any colour) has {r['country']} won in total?", "n", per - half)

    # ---- multi-hop: traversals ----
    sport_rows = kg.select(PFX + 'SELECT DISTINCT ?name ?sport WHERE { ?p oly:participationAthlete ?a ; '
                                 'oly:wonMedal ?m ; oly:participationEvent/oly:eventSport ?sp . '
                                 '?a rdfs:label ?name . ?sp rdfs:label ?sport } LIMIT 4000')
    add("multi-hop", "medal_sport", sport_rows,
        lambda r: f"In which sport did the Olympian {r['name']} win an Olympic medal?", "sport", half)
    host_rows = kg.select(PFX + 'SELECT ?edition ?country WHERE { ?g a oly:OlympicGames ; rdfs:label ?edition ; '
                                'oly:hostCity ?city . ?city oly:locatedInCountry ?co . ?co rdfs:label ?country } '
                                'LIMIT 400')
    add("multi-hop", "host_country", host_rows,
        lambda r: f"In which country was the {r['edition']} held?", "country", per - half)

    # ---- temporal ----
    span_rows = kg.select(PFX + 'SELECT ?name (COUNT(DISTINCT ?g) AS ?n) WHERE { ?p oly:participationAthlete ?a ; '
                                'oly:participationGames ?g . ?a rdfs:label ?name } GROUP BY ?name '
                                'HAVING(COUNT(DISTINCT ?g) >= 2) LIMIT 4000')
    add("temporal", "games_count", span_rows,
        lambda r: f"In how many different editions of the Olympic Games did {r['name']} compete?", "n", half)
    first_rows = kg.select(PFX + 'SELECT ?name (MIN(?y) AS ?year) WHERE { ?p oly:participationAthlete ?a ; '
                                 'oly:participationGames/oly:year ?y . ?a rdfs:label ?name } GROUP BY ?name LIMIT 4000')
    add("temporal", "first_year", first_rows,
        lambda r: f"In which year did {r['name']} first compete at the Olympic Games?", "year", per - half)

    for i, it in enumerate(items):
        it["id"] = f"q{i:03d}"
        it["gold"] = str(it["gold"]).replace("^^<http://www.w3.org/2001/XMLSchema#gYear>", "")
    return items


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-category", type=int, default=50)
    ap.add_argument("--seed", type=int, default=13)
    a = ap.parse_args(argv)
    kg = KG()
    items = gen(kg, a.per_category, a.seed)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(items, indent=1, ensure_ascii=False), encoding="utf-8")
    from collections import Counter
    print("generated", len(items), "questions:", dict(Counter(i["category"] for i in items)))
    print("wrote", OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
