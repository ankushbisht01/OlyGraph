#!/usr/bin/env python3
"""Vector index over verbalized OlyGraph facts for the VectorRAG baseline.

Streams data/rdf/olympics.nt once into natural-language "fact sentences" (one per participation,
one bio per athlete, one per Games), then indexes them with a pluggable backend:

  * dense  — HuggingFace sentence-transformer embeddings (default: all-MiniLM-L6-v2; override with
             EMBED_MODEL / EMBED_BACKEND). The canonical *semantic* vector-RAG baseline. Falls back
             to fastembed (ONNX) or model2vec (static) if torch is unavailable.
  * tfidf  — TF-IDF (no extra deps; sparse lexical retrieval). Fallback / lexical ablation.

Build:  ./.venv/bin/python src/rag/vector_index.py                 # auto (dense if available)
        ./.venv/bin/python src/rag/vector_index.py --backend tfidf
        ./.venv/bin/python src/rag/vector_index.py --backend dense --limit 50000
"""
from __future__ import annotations

import argparse
import json
import os
import pickle
import re
import sys
from pathlib import Path

import numpy as np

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
    if tok.startswith("<") and tok.endswith(">"):
        return tok[1:-1], True
    m = re.match(r'"(.*)"', tok)
    return (m.group(1) if m else tok), False


def _local(uri: str) -> str:
    return uri.split("#")[-1].split("/")[-1]


def build_documents(limit: int | None) -> list[str]:
    label, year, season, ev_sport = {}, {}, {}, {}
    host_city, city_country, parts, bios = {}, {}, {}, {}

    print(f"streaming {NT.name} ...", flush=True)
    with NT.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = TRIPLE.match(line)
            if not m:
                continue
            s, p, otok = m.group(1), m.group(2), m.group(3)
            o, _ = _obj(otok)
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
    for g, city_uri in host_city.items():
        city = label.get(city_uri, "")
        country = label.get(city_country.get(city_uri, ""), "")
        gl = label.get(g, "the Olympic Games")
        docs.append(f"The {year.get(g, '')} {season.get(g, '')} Olympic Games ({gl}) "
                    f"were hosted in {city}, {country}.".replace("  ", " "))

    for d in parts.values():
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
            return docs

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
    return docs


# --------------------------------------------------------------------------- embedders
_DEFAULT_MODELS = {
    "sentence-transformers": "sentence-transformers/all-MiniLM-L6-v2",
    "fastembed": "sentence-transformers/all-MiniLM-L6-v2",
    "model2vec": "minishlab/potion-base-8M",
}


def _make_embedder(backend: str, model: str | None):
    model = model or _DEFAULT_MODELS[backend]
    short = model.split("/")[-1]
    if backend in ("sentence-transformers", "st"):
        from sentence_transformers import SentenceTransformer
        sm = SentenceTransformer(model)

        def enc(texts):
            return sm.encode(list(texts), batch_size=256, convert_to_numpy=True,
                             show_progress_bar=False).astype("float32")
        return enc, f"sentence-transformers/{short}"
    if backend == "fastembed":
        from fastembed import TextEmbedding
        fm = TextEmbedding(model)

        def enc(texts):
            return np.asarray(list(fm.embed(list(texts))), dtype="float32")
        return enc, f"fastembed/{short}"
    if backend == "model2vec":
        from model2vec import StaticModel
        mm = StaticModel.from_pretrained(model)

        def enc(texts):
            return np.asarray(mm.encode(list(texts)), dtype="float32")
        return enc, f"model2vec/{short}"
    raise ValueError(f"unknown EMBED_BACKEND '{backend}'")


def get_embedder():
    """Return (encode_fn, name). Honours EMBED_BACKEND / EMBED_MODEL; otherwise prefers a
    HuggingFace sentence-transformer, then fastembed (ONNX), then model2vec (static).
    Build and query must use the same model, so resolution is deterministic."""
    backend = os.environ.get("EMBED_BACKEND")
    model = os.environ.get("EMBED_MODEL")
    order = [backend] if backend else ["sentence-transformers", "fastembed", "model2vec"]
    errors = []
    for b in order:
        try:
            return _make_embedder(b, model)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{b}: {str(e).splitlines()[0]}")
    raise RuntimeError("No embedding backend available (" + " | ".join(errors)
                       + "). Or build with --backend tfidf.")


def _normalize(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return m / n


def _encode_all(enc, docs: list[str], batch: int = 4096) -> np.ndarray:
    first = enc(docs[:1])
    out = np.empty((len(docs), first.shape[1]), dtype="float32")
    out[0] = first[0]
    for i in range(1, len(docs), batch):
        chunk = docs[i:i + batch]
        out[i:i + len(chunk)] = enc(chunk)
        print(f"  embedded {min(i + len(chunk), len(docs)):,}/{len(docs):,}", end="\r", flush=True)
    print()
    return out


# --------------------------------------------------------------------------- build
def build(backend: str, limit: int | None) -> None:
    docs = build_documents(limit)
    DIR.mkdir(exist_ok=True)
    (DIR / "docs.txt").write_text("\n".join(d.replace("\n", " ") for d in docs), encoding="utf-8")

    if backend == "auto":
        backend = "tfidf"
        try:
            get_embedder(); backend = "dense"
        except Exception:
            print("  (no embedder available -> TF-IDF)")

    if backend == "dense":
        enc, name = get_embedder()
        print(f"  {len(docs):,} docs; embedding with {name} ...", flush=True)
        embs = _normalize(_encode_all(enc, docs))
        np.save(DIR / "embeddings.npy", embs)
        meta = {"backend": "dense", "model": name, "dim": int(embs.shape[1]), "n": len(docs)}
    else:
        from scipy.sparse import save_npz
        from sklearn.feature_extraction.text import TfidfVectorizer
        print(f"  {len(docs):,} docs; fitting TF-IDF ...", flush=True)
        vec = TfidfVectorizer(min_df=2, sublinear_tf=True, max_features=200_000, stop_words="english")
        save_npz(DIR / "matrix.npz", vec.fit_transform(docs))
        (DIR / "vectorizer.pkl").write_bytes(pickle.dumps(vec))
        meta = {"backend": "tfidf", "model": "tfidf", "n": len(docs)}

    (DIR / "meta.json").write_text(json.dumps(meta))
    print(f"  saved {meta['backend']} index ({meta['model']}) to {DIR.relative_to(ROOT)}/")


# --------------------------------------------------------------------------- query
class VectorIndex:
    def __init__(self, meta, docs):
        self.meta, self.docs = meta, docs

    @classmethod
    def load(cls) -> "VectorIndex":
        if not (DIR / "meta.json").exists():
            raise RuntimeError("No vector index. Build it: python src/rag/vector_index.py")
        meta = json.loads((DIR / "meta.json").read_text())
        docs = (DIR / "docs.txt").read_text(encoding="utf-8").split("\n")
        return (DenseIndex if meta["backend"] == "dense" else TfidfIndex)(meta, docs)

    def search(self, query: str, k: int = 8) -> list[str]:
        raise NotImplementedError


class DenseIndex(VectorIndex):
    def __init__(self, meta, docs):
        super().__init__(meta, docs)
        self.embs = np.load(DIR / "embeddings.npy")
        self.enc, _ = get_embedder()

    def search(self, query: str, k: int = 8) -> list[str]:
        q = _normalize(self.enc([query]))[0]
        sims = self.embs @ q
        top = np.argsort(-sims)[:k]
        return [self.docs[i] for i in top if sims[i] > 0]


class TfidfIndex(VectorIndex):
    def __init__(self, meta, docs):
        super().__init__(meta, docs)
        from scipy.sparse import load_npz
        self.vec = pickle.loads((DIR / "vectorizer.pkl").read_bytes())
        self.matrix = load_npz(DIR / "matrix.npz")

    def search(self, query: str, k: int = 8) -> list[str]:
        from sklearn.metrics.pairwise import linear_kernel
        sims = linear_kernel(self.vec.transform([query]), self.matrix).ravel()
        top = np.argsort(-sims)[:k]
        return [self.docs[i] for i in top if sims[i] > 0]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["auto", "dense", "tfidf"], default="auto")
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    build(a.backend, a.limit)
    sys.exit(0)
