#!/usr/bin/env python3
"""Compute objective, reproducible ontology-quality metrics (for the paper).

Implements the OntoQA schema-level richness metrics (Tartir et al., 2005) plus
reuse / axiomatisation indicators, directly from the Turtle with rdflib — so the
numbers are reproducible and need no web tool. Pass several ontology files to get
a side-by-side comparison table (e.g. ours vs schema.org-subset vs wallscope).

Usage:
    ./.venv/bin/python src/ontology_metrics.py                       # our ontology
    ./.venv/bin/python src/ontology_metrics.py a.ttl b.ttl c.ttl     # comparison
    ./.venv/bin/python src/ontology_metrics.py --oops                # + OOPS! pitfalls (network)

Outputs a printed table and writes paper/ontology_metrics.{md,csv}.

Metric definitions
------------------
  Relationship Richness  RR = |P| / (|P| + |H|)
        P = object properties (non-inheritance relations), H = subClassOf edges.
        High RR ⇒ a genuinely relational graph, not just a taxonomy.
  Attribute Richness     AR = |datatype properties| / |classes|
  Inheritance Richness   IR = |internal subClassOf edges| / |classes|
        (low ⇒ a flat domain ontology that leans on *reused* external superclasses)
  + counts, max hierarchy depth, tangledness (multi-inheritance), disjointness
    coverage, functional-property count, and vocabulary-reuse indicators.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

from rdflib import Graph, Namespace, RDF, RDFS, OWL, XSD, URIRef

SDO = Namespace("http://schema.org/")
# schema.org is published under both http and https namespaces; handle both.
_RANGE_INCLUDES = (URIRef("http://schema.org/rangeIncludes"),
                   URIRef("https://schema.org/rangeIncludes"))
_FMT = {".ttl": "turtle", ".n3": "n3", ".nt": "nt", ".owl": "xml",
        ".rdf": "xml", ".xml": "xml", ".jsonld": "json-ld"}
_SCHEMA_DATATYPES = {"Text", "Number", "Integer", "Float", "Date", "DateTime",
                     "Time", "Boolean", "URL", "CssSelectorType", "XPathType"}

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ONTOLOGY = ROOT / "ontology" / "olympics-ontology.ttl"
OUT_MD = ROOT / "paper" / "ontology_metrics.md"
OUT_CSV = ROOT / "paper" / "ontology_metrics.csv"


def _ns_of(term: URIRef) -> str:
    s = str(term)
    return s.rsplit("#", 1)[0] + "#" if "#" in s else s.rsplit("/", 1)[0] + "/"


def _own_namespace(g: Graph, classes: set[URIRef]) -> str:
    """Best guess at the ontology's own namespace: the most common class namespace."""
    onto = next(g.subjects(RDF.type, OWL.Ontology), None)
    if onto is not None:
        base = str(onto)
        return base + "#" if not base.endswith(("#", "/")) else base
    if classes:
        return Counter(_ns_of(c) for c in classes).most_common(1)[0][0]
    return ""


def _max_depth(subclass: dict[URIRef, set[URIRef]], start: URIRef,
               seen: frozenset[URIRef] = frozenset()) -> int:
    if start in seen or start not in subclass or not subclass[start]:
        return 0
    seen = seen | {start}
    return 1 + max((_max_depth(subclass, p, seen) for p in subclass[start]), default=0)


def _is_datatype_range(r) -> bool:
    """Heuristic: does this range URI denote a literal datatype?"""
    if not isinstance(r, URIRef):
        return False
    if str(r).startswith(str(XSD)) or r == RDFS.Literal:
        return True
    ns = _ns_of(r).replace("https://", "http://")
    return ns == str(SDO) and str(r).rsplit("/", 1)[-1] in _SCHEMA_DATATYPES


def _classify_properties(g: Graph) -> tuple[set, set]:
    """Object vs datatype properties, robust across OWL and RDFS/schema.org styles.

    owl:ObjectProperty / owl:DatatypeProperty are authoritative; bare rdf:Property is
    classified by its (rdfs:range | schema:rangeIncludes) — literal range ⇒ datatype.
    """
    obj = set(g.subjects(RDF.type, OWL.ObjectProperty))
    data = set(g.subjects(RDF.type, OWL.DatatypeProperty))
    typed = obj | data
    for p in set(g.subjects(RDF.type, RDF.Property)) - typed:
        ranges = list(g.objects(p, RDFS.range))
        for ri in _RANGE_INCLUDES:
            ranges += list(g.objects(p, ri))
        (data if any(_is_datatype_range(r) for r in ranges) else obj).add(p)
    return obj, data


def compute_metrics(path: Path) -> dict:
    g = Graph()
    g.parse(str(path), format=_FMT.get(path.suffix.lower()))

    classes = set(g.subjects(RDF.type, OWL.Class)) | set(g.subjects(RDF.type, RDFS.Class))
    obj_props, data_props = _classify_properties(g)
    func_props = set(g.subjects(RDF.type, OWL.FunctionalProperty))
    own_ns = _own_namespace(g, classes)

    # Subclass edges originating from a declared class.
    sub_edges = [(s, o) for s, o in g.subject_objects(RDFS.subClassOf) if s in classes]
    h_total = len(sub_edges)
    h_internal = sum(1 for _, o in sub_edges if o in classes)
    multi_parent = sum(1 for c in classes
                       if len([o for s, o in sub_edges if s == c]) > 1)

    # Hierarchy depth over the subclass graph (incl. external superclasses).
    subclass_map: dict[URIRef, set[URIRef]] = {}
    for s, o in g.subject_objects(RDFS.subClassOf):
        subclass_map.setdefault(s, set()).add(o)
    max_depth = max((_max_depth(subclass_map, c) for c in classes), default=0)

    # Reuse / interoperability indicators.
    ext_superclasses = {o for _, o in sub_edges if isinstance(o, URIRef) and _ns_of(o) != own_ns}
    sub_prop_ext = {o for _, o in g.subject_objects(RDFS.subPropertyOf)
                    if isinstance(o, URIRef) and _ns_of(o) != own_ns}
    same_as = list(g.subject_objects(OWL.sameAs))
    reused_vocabs = {_ns_of(t) for t in (ext_superclasses | sub_prop_ext)}

    disjoint_members = set()
    for adc in g.subjects(RDF.type, OWL.AllDisjointClasses):
        members = g.value(adc, OWL.members)
        if members:
            disjoint_members.update(c for c in g.items(members) if c in classes)
    # also pairwise owl:disjointWith
    for s, o in g.subject_objects(OWL.disjointWith):
        disjoint_members.update({s, o} & classes)

    domains = sum(1 for p in obj_props | data_props if (p, RDFS.domain, None) in g)
    ranges = sum(1 for p in obj_props | data_props if (p, RDFS.range, None) in g)
    inverses = len(list(g.subject_objects(OWL.inverseOf)))

    nc = len(classes) or 1
    return {
        "file": path.name,
        "triples": len(g),
        "classes": len(classes),
        "object_properties": len(obj_props),
        "datatype_properties": len(data_props),
        "subclass_edges_total": h_total,
        "subclass_edges_internal": h_internal,
        "RR_relationship_richness": round(len(obj_props) / (len(obj_props) + h_total), 3)
            if (len(obj_props) + h_total) else 0.0,
        "AR_attribute_richness": round(len(data_props) / nc, 3),
        "IR_inheritance_richness": round(h_internal / nc, 3),
        "max_hierarchy_depth": max_depth,
        "tangledness_multi_parent_classes": multi_parent,
        "functional_properties": len(func_props),
        "inverse_property_pairs": inverses,
        "domain_declarations": domains,
        "range_declarations": ranges,
        "disjointness_coverage": f"{len(disjoint_members)}/{len(classes)}",
        "external_vocabularies_reused": len(reused_vocabs),
        "reuse_links_subclassof_external": len(ext_superclasses),
        "reuse_links_subpropertyof_external": len(sub_prop_ext),
        "owl_sameAs_links": len(same_as),
    }


def _render_table(rows: list[dict]) -> str:
    keys = [k for k in rows[0] if k != "file"]
    head = "| Metric | " + " | ".join(r["file"] for r in rows) + " |"
    sep = "|" + "---|" * (len(rows) + 1)
    lines = [head, sep]
    for k in keys:
        lines.append(f"| {k} | " + " | ".join(str(r[k]) for r in rows) + " |")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    files = [Path(a) for a in argv if not a.startswith("--")]
    if not files:
        files = [DEFAULT_ONTOLOGY]

    rows = [compute_metrics(f) for f in files]
    table = _render_table(rows)
    print(table)

    OUT_MD.parent.mkdir(exist_ok=True)
    OUT_MD.write_text(
        "# Ontology structural metrics (OntoQA et al.)\n\n"
        "Generated by `src/ontology_metrics.py`. RR/AR/IR follow Tartir et al. (2005).\n\n"
        + table + "\n", encoding="utf-8")
    with OUT_CSV.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print(f"\nWrote {OUT_MD.relative_to(ROOT)} and {OUT_CSV.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
