"""SPARQL access to the OlyGraph endpoint + helpers used by the RAG methods:
schema summary (for text-to-SPARQL), label search and k-hop subgraph extraction (for subgraph-RAG).
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path

from rdflib import Graph, RDFS, OWL, RDF
from rdflib.namespace import DCTERMS

from . import config

ONTOLOGY = config.ROOT / "ontology" / "olympics-ontology.ttl"
EXAMPLES = config.ROOT / "queries" / "examples.sparql"
OLY = "http://w3id.org/olympics/ontology#"


class KG:
    def __init__(self, endpoint: str | None = None):
        self.endpoint = endpoint or config.SPARQL_ENDPOINT

    def select(self, sparql: str) -> list[dict]:
        """Run a SELECT and return rows as {var: value} dicts."""
        url = f"{self.endpoint}?{urllib.parse.urlencode({'query': sparql})}"
        req = urllib.request.Request(url, headers={"Accept": "application/sparql-results+json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())
        rows = []
        for b in data["results"]["bindings"]:
            rows.append({k: v["value"] for k, v in b.items()})
        return rows

    # -- schema + few-shot for text-to-SPARQL --
    @staticmethod
    @lru_cache(maxsize=1)
    def schema_text() -> str:
        g = Graph(); g.parse(ONTOLOGY, format="turtle")

        def local(u): return str(u).split("#")[-1].split("/")[-1]
        lines = ["# OlyGraph ontology (prefix oly: <%s>)" % OLY, "",
                 "Instances use the prefix res: <http://w3id.org/olympics/resource/>.",
                 "Every resource has rdfs:label. Medals are individuals oly:GoldMedal/"
                 "oly:SilverMedal/oly:BronzeMedal; seasons oly:Summer/oly:Winter.", "", "Classes:"]
        for c in sorted(g.subjects(RDF.type, OWL.Class)):
            if str(c).startswith(OLY):
                cm = g.value(c, RDFS.comment)
                lines.append(f"  oly:{local(c)} — {cm}" if cm else f"  oly:{local(c)}")
        lines.append("\nObject properties (domain -> range):")
        for p in sorted(g.subjects(RDF.type, OWL.ObjectProperty)):
            if str(p).startswith(OLY):
                d, r = g.value(p, RDFS.domain), g.value(p, RDFS.range)
                lines.append(f"  oly:{local(p)} ({local(d) if d else '?'} -> {local(r) if r else '?'})")
        lines.append("\nDatatype properties (domain -> type):")
        for p in sorted(g.subjects(RDF.type, OWL.DatatypeProperty)):
            if str(p).startswith(OLY):
                d, r = g.value(p, RDFS.domain), g.value(p, RDFS.range)
                lines.append(f"  oly:{local(p)} ({local(d) if d else '?'} -> {local(r) if r else '?'})")
        return "\n".join(lines)

    @staticmethod
    @lru_cache(maxsize=1)
    def examples_text() -> str:
        return EXAMPLES.read_text() if EXAMPLES.exists() else ""

    # -- entity linking + subgraph for subgraph-RAG --
    def search_label(self, text: str, limit: int = 5) -> list[dict]:
        text = text.replace('"', '').replace("\\", "")
        q = f"""PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?s ?label WHERE {{
  ?s rdfs:label ?label .
  FILTER(LCASE(STR(?label)) = LCASE("{text}"))
}} LIMIT {limit}"""
        rows = self.select(q)
        if rows:
            return rows
        # fall back to substring match
        q2 = q.replace(f'LCASE(STR(?label)) = LCASE("{text}")',
                       f'CONTAINS(LCASE(STR(?label)), LCASE("{text}"))')
        return self.select(q2)

    def subgraph(self, uris: list[str], limit_per: int = 80) -> list[str]:
        """Linearize the neighbourhood of the given resources, including the n-ary participation
        nodes that point at them (so an athlete's medals/events/Games are captured), as athlete-
        centric readable triples."""
        if not uris:
            return []
        values = " ".join(f"<{u}>" for u in uris)
        q = f"""PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dct: <http://purl.org/dc/terms/>
SELECT ?sl ?mid ?p ?o ?ol WHERE {{
  VALUES ?seed {{ {values} }}
  ?seed rdfs:label ?sl .
  {{ ?seed ?p ?o . OPTIONAL {{ ?o rdfs:label ?ol }} }}
  UNION
  {{ ?mid ?pin ?seed . ?mid ?p ?o . OPTIONAL {{ ?o rdfs:label ?ol }} }}
  FILTER(?p NOT IN (rdfs:label, dct:description))
}} LIMIT {limit_per * len(uris)}"""

        def loc(x: str) -> str:
            return x.split("#")[-1].split("/")[-1] if str(x).startswith("http") else x

        direct, groups = [], {}
        for r in self.select(q):
            s, p = r.get("sl", "?"), loc(r["p"])
            if p == "type":
                continue
            o = loc(r.get("ol") or r.get("o", ""))
            if r.get("mid"):  # facts of a node pointing at the seed (e.g. a participation)
                g = groups.setdefault(r["mid"], {"seed": s, "facts": []})
                g["facts"].append(f"{p}={o}")
            else:
                direct.append(f"{s} — {p}: {o}")
        # one grouped line per intermediate node keeps medal+event+Games together
        lines = list(dict.fromkeys(direct))
        for g in groups.values():
            lines.append(f"{g['seed']} — {{ {'; '.join(dict.fromkeys(g['facts']))} }}")
        return lines
