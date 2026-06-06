#!/usr/bin/env python3
"""TF-IDF vector index over verbalized OlyGraph facts (free, no GPU/torch) for the VectorRAG baseline.

Streams data/rdf/olympics.nt once, turns it into natural-language "fact sentences"
(one per participation + one bio per athlete), TF-IDF-vectorizes them, and persists the index to
rag_index/. This is the classic *unstructured* RAG baseline to contrast with the KG methods.

Build:  ./.venv/bin/python src/rag/vector_index.py            # full
        ./.venv/bin/python src/rag/vector_index.py --limit 50000
"""
from __future__ import annotations

import argparse
import pickle
import re
import sys
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.sparse import save_npz, load_npz
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

ROOT = Path(__file__).resolve().parents[2]
NT = ROOT / "data" / "rdf" / "olympics.nt"
DIR = ROOT / "rag_index"
OLY = "http://w3id.org/olympics/ontology#"
DCT_DESC = "http://purl.org/dc/terms/description"
LABEL = "http://www.w3.org/2000/01/rdf-schema#label"
TRIPLE = re.compile(r'^\s*<([^>]*)>\s+<([^>]*)>\s+(.+?)\s*\.\s*$')
MEDAL_WORD = {"GoldMedal": "won the gold medal in", "SilverMedal": "won the silver medal in",
              "BronzeMedal": "won the bronze medal in"}


def _obj(tok: str) -> tuple[str, bool]:
    """Return (value, is_uri)."""
    if tok.startswith("<") and tok.endswith(">"):
        return tok[1:-1], True
    m = re.match(r'"(.*)"', tok)
    return (m.group(1) if m else tok), False


def _local(uri: str) -> str:
    return uri.split("#")[-1].split("/")[-1]


def build(limit: int | None) -> None:
    label: dict[str, str] = {}
    year: dict[str, str] = {}
    season: dict[str, str] = {}
    ev_sport: dict[str, str] = {}
    host_city: dict[str, str] = {}
    city_country: dict[str, str] = {}
    parts: dict[str, dict] = {}
    bios: dict[str, dict] = {}

    print(f"streaming {NT.name} ...", flush=True)
    with NT.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = TRIPLE.match(line)
            if not m:
                continue
            s, p, otok = m.group(1), m.group(2), m.group(3)
            o, is_uri = _obj(otok)
            if p == LABEL:
                label[s] = o
            elif p == DCT_DESC:
                bios.setdefault(s, {})["desc"] = o
            elif p.startswith(OLY):
                lp = p[len(OLY):]
                if lp == "year": year[s] = o
                elif lp == "season": season[s] = _local(o)
                elif lp == "eventSport": ev_sport[s] = o
                elif lp == "hostCity": host_city[s] = o
                elif lp == "locatedInCountry": city_country[s] = o
                elif lp in ("participationAthlete", "participationEvent", "participationGames",
                            "participationNOC", "wonMedal", "rank"):
                    parts.setdefault(s, {})[lp] = o
                elif lp in ("sex", "birthDate", "heightCm", "weightKg", "nationality"):
                    bios.setdefault(s, {})[lp] = o

    docs: list[str] = []
    # Games (host city) sentences — only 64, always included
    for g, city_uri in host_city.items():
        city = label.get(city_uri, "")
        country = label.get(city_country.get(city_uri, ""), "")
        gl = label.get(g, "the Olympic Games")
        docs.append(f"The {year.get(g, '')} {season.get(g, '')} Olympic Games ({gl}) "
                    f"were hosted in {city}, {country}.".replace("  ", " "))

    # participation fact sentences
    for pid, d in parts.items():
        ath = label.get(d.get("participationAthlete", ""), "An athlete")
        ev = label.get(d.get("participationEvent", ""), "an event")
        sport = label.get(ev_sport.get(d.get("participationEvent", ""), ""), "")
        g = d.get("participationGames", "")
        yr, seas = year.get(g, ""), season.get(g, "")
        noc = label.get(d.get("participationNOC", ""), "")
        verb = MEDAL_WORD.get(_local(d.get("wonMedal", "")), "competed in")
        sent = f"{ath} {verb} {ev}"
        if sport and sport.lower() not in ev.lower():
            sent += f" ({sport})"
        if yr:
            sent += f" at the {yr} {seas} Olympics".rstrip()
        if noc:
            sent += f", representing {noc}"
        docs.append(sent + ".")
        if limit and len(docs) >= limit:
            break
    # athlete bio sentences
    if not limit or len(docs) < limit:
        for aid, b in bios.items():
            nm = label.get(aid)
            if not nm:
                continue
            bits = [f"{nm} is an Olympic athlete"]
            if b.get("sex"): bits.append(b["sex"].lower())
            if b.get("birthDate"): bits.append(f"born {b['birthDate']}")
            if b.get("heightCm"): bits.append(f"{b['heightCm']} cm")
            if b.get("weightKg"): bits.append(f"{b['weightKg']} kg")
            sent = ", ".join(bits) + "."
            if b.get("desc"): sent += " " + b["desc"]
            docs.append(sent)
            if limit and len(docs) >= limit:
                break

    print(f"  {len(docs):,} fact documents; fitting TF-IDF ...", flush=True)
    vec = TfidfVectorizer(min_df=2, sublinear_tf=True, max_features=200_000, stop_words="english")
    matrix = vec.fit_transform(docs)

    DIR.mkdir(exist_ok=True)
    save_npz(DIR / "matrix.npz", matrix)
    (DIR / "vectorizer.pkl").write_bytes(pickle.dumps(vec))
    (DIR / "docs.txt").write_text("\n".join(d.replace("\n", " ") for d in docs), encoding="utf-8")
    print(f"  saved index to {DIR.relative_to(ROOT)}/  (vocab={len(vec.vocabulary_):,})")


class VectorIndex:
    def __init__(self, vec, matrix, docs):
        self.vec, self.matrix, self.docs = vec, matrix, docs

    @classmethod
    def load(cls) -> "VectorIndex":
        if not (DIR / "matrix.npz").exists():
            raise RuntimeError("No vector index. Build it: python src/rag/vector_index.py")
        vec = pickle.loads((DIR / "vectorizer.pkl").read_bytes())
        matrix = load_npz(DIR / "matrix.npz")
        docs = (DIR / "docs.txt").read_text(encoding="utf-8").split("\n")
        return cls(vec, matrix, docs)

    def search(self, query: str, k: int = 8) -> list[str]:
        sims = linear_kernel(self.vec.transform([query]), self.matrix).ravel()
        top = np.argsort(-sims)[:k]
        return [self.docs[i] for i in top if sims[i] > 0]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="cap number of documents")
    build(ap.parse_args().limit)
    sys.exit(0)
