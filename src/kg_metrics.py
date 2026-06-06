#!/usr/bin/env python3
"""Profile and COMPARE knowledge graphs (the Phase-2 data-level analogue of ontology_metrics.py).

Streams N-Triples (memory-light; no full graph load) and computes LODStats-style statistics plus
Linked-Data quality indicators grounded in Zaveri et al. (2016) dimensions — size, schema usage,
interlinking, typing/completeness. Pass several dumps to get a side-by-side comparison table
(e.g. OlyGraph vs the wallscope Olympic KG).

A "KG" can span several files (e.g. data + sameAs links) via `label:file1,file2`.

Usage:
    ./.venv/bin/python src/kg_metrics.py "OlyGraph:data/rdf/olympics.nt,data/rdf/sameas.nt" \
                                         "wallscope:data/external/wallscope-olympics.nt"
"""
from __future__ import annotations

import csv
import gzip
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_MD = ROOT / "paper" / "kg_metrics.md"
OUT_CSV = ROOT / "paper" / "kg_metrics.csv"

RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
SAMEAS = "http://www.w3.org/2002/07/owl#sameAs"
# subject  predicate  object  .   (object may be <uri>, _:bnode, or a "literal"…)
TRIPLE = re.compile(r'^\s*(<[^>]*>|_:\S+)\s+<([^>]*)>\s+(.+?)\s*\.\s*$')


def _ns(uri: str) -> str:
    return uri.rsplit("#", 1)[0] + "#" if "#" in uri else uri.rsplit("/", 1)[0] + "/"


def _open(path: Path):
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if path.suffix == ".gz" \
        else path.open("r", encoding="utf-8", errors="replace")


def profile(paths: list[Path], label: str) -> dict:
    subjects: set[str] = set()
    predicates: set[str] = set()
    obj_uris: set[str] = set()
    classes: set[str] = set()
    typed_subjects: set[str] = set()
    pred_namespaces: set[str] = set()
    sameas_targets_ns: set[str] = set()
    out_degree: Counter[str] = Counter()
    triples = literal_triples = sameas = 0

    for path in paths:
        with _open(path) as fh:
            for line in fh:
                if not line or line[0] == "#":
                    continue
                m = TRIPLE.match(line)
                if not m:
                    continue
                s, p, o = m.group(1), m.group(2), m.group(3)
                triples += 1
                subjects.add(s)
                out_degree[s] += 1
                predicates.add(p)
                pred_namespaces.add(_ns(p))
                if o.startswith("<") and o.endswith(">"):
                    obj_uris.add(o[1:-1])
                else:
                    literal_triples += 1
                if p == RDF_TYPE:
                    typed_subjects.add(s)
                    if o.startswith("<"):
                        classes.add(o[1:-1])
                elif p == SAMEAS:
                    sameas += 1
                    if o.startswith("<"):
                        sameas_targets_ns.add(_ns(o[1:-1]))

    ns = len(subjects) or 1
    return {
        "dump": label,
        "triples": triples,
        "distinct_subjects (entities)": len(subjects),
        "distinct_predicates": len(predicates),
        "distinct_object_URIs": len(obj_uris),
        "distinct_classes": len(classes),
        "vocabularies_used (pred ns)": len(pred_namespaces),
        "literal_triples": literal_triples,
        "literal_ratio": round(literal_triples / triples, 3) if triples else 0.0,
        "avg_out_degree": round(triples / ns, 2),
        "max_out_degree": max(out_degree.values()) if out_degree else 0,
        "typed_subject_ratio": round(len(typed_subjects) / ns, 3),
        "owl_sameAs_links": sameas,
        "sameAs_per_entity": round(sameas / ns, 4),
        "interlinked_namespaces": len(sameas_targets_ns),
    }


def _render(rows: list[dict]) -> str:
    keys = [k for k in rows[0] if k != "dump"]
    head = "| Metric | " + " | ".join(r["dump"] for r in rows) + " |"
    sep = "|" + "---|" * (len(rows) + 1)
    out = [head, sep]
    for k in keys:
        out.append(f"| {k} | " + " | ".join(f"{r[k]:,}" if isinstance(r[k], int) else str(r[k])
                                             for r in rows) + " |")
    return "\n".join(out)


def _parse_arg(arg: str) -> tuple[str, list[Path]]:
    """Parse 'label:file1,file2' (or a bare path) into (label, [paths])."""
    if ":" in arg and not arg.split(":", 1)[0].endswith((".nt", ".gz")):
        label, files = arg.split(":", 1)
    else:
        label, files = Path(arg.split(",")[0]).stem, arg
    return label, [Path(f) for f in files.split(",")]


def main(argv: list[str]) -> int:
    specs = [_parse_arg(a) for a in argv] or \
        [("OlyGraph", [ROOT / "data" / "rdf" / "olympics.nt", ROOT / "data" / "rdf" / "sameas.nt"])]
    missing = [p for _, ps in specs for p in ps if not p.exists()]
    if missing:
        print("Missing:", *[str(m) for m in missing], sep="\n  "); return 1
    rows = []
    for label, ps in specs:
        print(f"profiling {label} ({len(ps)} file(s)) ...", flush=True)
        rows.append(profile(ps, label))
    table = _render(rows)
    print("\n" + table)

    OUT_MD.parent.mkdir(exist_ok=True)
    OUT_MD.write_text(
        "# Knowledge-graph comparison (LODStats-style statistics + Zaveri quality indicators)\n\n"
        "Generated by `src/kg_metrics.py` (streaming N-Triples). Metrics follow LODStats criteria and "
        "Linked-Data quality dimensions from Zaveri et al. (2016).\n\n" + table + "\n",
        encoding="utf-8")
    with OUT_CSV.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(f"\nWrote {OUT_MD.relative_to(ROOT)} and {OUT_CSV.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
