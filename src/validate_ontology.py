#!/usr/bin/env python3
"""Validate the Olympic ontology and SHACL shapes.

Pure-Python, no Java required. Performs four checks:

  1. Syntax  — the ontology and shapes parse as Turtle.
  2. Structure — every owl:ObjectProperty / owl:DatatypeProperty declares a domain and range,
     and every rdfs:domain/range/subClassOf target is a declared class (no dangling refs).
  3. Reasoning — run the OWL-RL reasoner; flag any individual inferred to be owl:Nothing
     (which would reveal a contradiction, e.g. a disjointness violation).
  4. SHACL — a small synthetic, *valid* instance graph must pass the shapes, and an
     intentionally *invalid* node must be reported. Confirms shapes + ontology are coherent.

Usage:  ./.venv/bin/python src/validate_ontology.py
Exit code 0 = all checks passed.
"""
from __future__ import annotations

import sys
from pathlib import Path

from rdflib import Graph, Namespace, RDF, RDFS, OWL, Literal, XSD
from rdflib.namespace import SH
import owlrl
from pyshacl import validate

ROOT = Path(__file__).resolve().parent.parent
ONTOLOGY = ROOT / "ontology" / "olympics-ontology.ttl"
SHAPES = ROOT / "ontology" / "shapes.ttl"

OLY = Namespace("http://w3id.org/olympics/ontology#")

PASS, FAIL = "\033[92mPASS\033[0m", "\033[91mFAIL\033[0m"


def load(path: Path) -> Graph:
    g = Graph()
    g.parse(path, format="turtle")
    return g


def check_syntax() -> tuple[bool, Graph, Graph]:
    onto = load(ONTOLOGY)
    shapes = load(SHAPES)
    print(f"  [{PASS}] Ontology parses: {len(onto)} triples")
    print(f"  [{PASS}] Shapes parse:   {len(shapes)} triples")
    return True, onto, shapes


def check_structure(onto: Graph) -> bool:
    ok = True
    classes = set(onto.subjects(RDF.type, OWL.Class))
    obj_props = set(onto.subjects(RDF.type, OWL.ObjectProperty))
    data_props = set(onto.subjects(RDF.type, OWL.DatatypeProperty))
    print(f"  Declared: {len(classes)} classes, {len(obj_props)} object properties, "
          f"{len(data_props)} datatype properties")

    # Every property in our namespace must have a domain and a range.
    for p in sorted(obj_props | data_props):
        if not str(p).startswith(str(OLY)):
            continue
        if (p, RDFS.domain, None) not in onto:
            print(f"  [{FAIL}] {p.n3()} has no rdfs:domain"); ok = False
        if (p, RDFS.range, None) not in onto:
            print(f"  [{FAIL}] {p.n3()} has no rdfs:range"); ok = False

    # Every oly: class referenced as a domain/range/subClassOf target must be declared.
    referenced = set()
    for pred in (RDFS.domain, RDFS.range, RDFS.subClassOf):
        referenced |= set(onto.objects(None, pred))
    for c in referenced:
        if str(c).startswith(str(OLY)) and c not in classes:
            print(f"  [{FAIL}] referenced but undeclared oly class: {c.n3()}"); ok = False

    if ok:
        print(f"  [{PASS}] All oly properties have domain+range; no dangling class references")
    return ok


def check_reasoning(onto: Graph) -> bool:
    g = Graph()
    for t in onto:
        g.add(t)
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
    nothing = list(g.subjects(RDF.type, OWL.Nothing))
    if nothing:
        print(f"  [{FAIL}] OWL-RL inferred owl:Nothing members (contradiction): {nothing}")
        return False
    print(f"  [{PASS}] OWL-RL closure computed ({len(g)} triples); no contradictions")
    return True


def _sample_valid_graph() -> Graph:
    """A minimal, schema-correct instance: one athlete winning gold in one event."""
    g = Graph()
    g.bind("oly", OLY)
    ath = OLY["athlete/1"]; games = OLY["games/2012-summer"]; city = OLY["city/london"]
    country = OLY["country/GBR"]; noc = OLY["noc/GBR"]; sport = OLY["sport/athletics"]
    event = OLY["event/2012-summer/athletics/100m-men"]; part = OLY["participation/1"]

    g.add((ath, RDF.type, OLY.Athlete)); g.add((ath, RDFS.label, Literal("Usain Bolt")))
    g.add((ath, OLY.sex, Literal("Male"))); g.add((ath, OLY.heightCm, Literal("195", datatype=XSD.decimal)))
    g.add((games, RDF.type, OLY.OlympicGames))
    g.add((games, OLY.year, Literal("2012", datatype=XSD.gYear)))
    g.add((games, OLY.season, OLY.Summer)); g.add((games, OLY.hostCity, city))
    g.add((city, RDF.type, OLY.City)); g.add((city, OLY.locatedInCountry, country))
    g.add((country, RDF.type, OLY.Country))
    g.add((noc, RDF.type, OLY.NOC)); g.add((noc, OLY.nocCode, Literal("GBR")))
    g.add((sport, RDF.type, OLY.Sport))
    g.add((event, RDF.type, OLY.Event)); g.add((event, OLY.eventSport, sport))
    g.add((event, OLY.eventAtGames, games)); g.add((event, OLY.isTeamEvent, Literal(False)))
    g.add((part, RDF.type, OLY.Participation))
    g.add((part, OLY.participationAthlete, ath)); g.add((part, OLY.participationEvent, event))
    g.add((part, OLY.participationNOC, noc)); g.add((part, OLY.wonMedal, OLY.GoldMedal))
    g.add((part, OLY.rank, Literal("1")))
    # The medal/season individuals come from the ontology, included at validation time.
    return g


def check_shacl(onto: Graph, shapes: Graph) -> bool:
    ok = True
    valid = _sample_valid_graph()
    data = valid + onto  # include ontology so individuals (GoldMedal, Summer) are typed
    conforms, _, text = validate(data, shacl_graph=shapes, inference="rdfs", advanced=True)
    if conforms:
        print(f"  [{PASS}] Valid synthetic instance graph conforms to SHACL shapes")
    else:
        print(f"  [{FAIL}] Valid instance unexpectedly failed SHACL:\n{text}"); ok = False

    # Negative test: an NOC with a bad code must be flagged.
    bad = Graph(); bad.bind("oly", OLY)
    bad.add((OLY["noc/bad"], RDF.type, OLY.NOC))
    bad.add((OLY["noc/bad"], OLY.nocCode, Literal("united states")))
    conforms2, _, _ = validate(bad + onto, shacl_graph=shapes, inference="rdfs", advanced=True)
    if not conforms2:
        print(f"  [{PASS}] Invalid NOC code correctly rejected by SHACL")
    else:
        print(f"  [{FAIL}] Invalid NOC code was NOT rejected"); ok = False
    return ok


def main() -> int:
    print("== 1. Syntax ==")
    _, onto, shapes = check_syntax()
    print("== 2. Structure ==")
    s_ok = check_structure(onto)
    print("== 3. Reasoning (OWL-RL) ==")
    r_ok = check_reasoning(onto)
    print("== 4. SHACL ==")
    sh_ok = check_shacl(onto, shapes)

    print("\n== Summary ==")
    all_ok = s_ok and r_ok and sh_ok
    print("All checks PASSED ✅" if all_ok else "Some checks FAILED ❌")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
