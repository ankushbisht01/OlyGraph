#!/usr/bin/env python3
"""Ask the OlyGraph RAG a question with one or all methods.

    ./.venv/bin/python -m src.rag.ask --method text2sparql "Who won the 2012 men's 100m?"
    ./.venv/bin/python -m src.rag.ask --all "How many gold medals has Norway won?"

Methods: llm_only, vector_rag, text2sparql, subgraph. Needs an LLM key (default Groq — set
GROQ_API_KEY in .env) and a SPARQL endpoint (default http://localhost:3030/olympics/sparql).
"""
from __future__ import annotations

import argparse
import sys

from .kg import KG
from .llm_client import LLM
from .methods import METHODS


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--method", choices=list(METHODS), default="text2sparql")
    ap.add_argument("--all", action="store_true", help="run every method")
    args = ap.parse_args(argv)

    llm = LLM()
    kg = KG()
    print(f"[{llm!r}  endpoint={kg.endpoint}]\n")
    names = list(METHODS) if args.all else [args.method]
    for name in names:
        try:
            res = METHODS[name](llm=llm, kg=kg).answer(args.question)
            print(f"── {name} ──")
            print(res["answer"])
            print(f"   provenance: {res.get('provenance')}\n")
        except Exception as e:  # noqa: BLE001
            print(f"── {name} ──\n   ERROR: {e}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
