"""The four compared QA methods over a common interface (Phase 3).

  A. LLMOnly      — closed-book parametric baseline
  B. VectorRAG    — TF-IDF retrieval over verbalized KG facts -> LLM   (unstructured RAG baseline)
  C. TextToSPARQL — LLM writes SPARQL over the schema -> execute -> LLM phrases the answer  (KG)
  D. SubgraphRAG  — entity-link -> k-hop neighbourhood -> linearize -> LLM                 (KG)

Each .answer(question) returns {answer, method, provenance, ...}.
"""
from __future__ import annotations

import json
import re

from .kg import KG
from .llm_client import LLM


def _strip_fences(text: str) -> str:
    m = re.search(r"```(?:sparql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    return (m.group(1) if m else text).strip()


class QAMethod:
    name = "base"

    def __init__(self, llm: LLM | None = None, kg: KG | None = None):
        self.llm = llm or LLM()
        self.kg = kg or KG()

    def answer(self, question: str) -> dict:
        raise NotImplementedError


class LLMOnly(QAMethod):
    name = "llm_only"
    SYS = ("You are an Olympic Games expert. Answer the question concisely and factually. "
           "If you are not sure, say you are unsure rather than guessing.")

    def answer(self, question: str) -> dict:
        ans = self.llm.complete(self.SYS, question, max_tokens=400)
        return {"method": self.name, "answer": ans, "provenance": "parametric (no retrieval)"}


class TextToSPARQL(QAMethod):
    name = "text2sparql"
    SYS = ("You translate natural-language questions into a single SPARQL query for the OlyGraph "
           "Olympic knowledge graph. Output ONLY the SPARQL query — no explanation, no code fences. "
           "Always declare the prefixes you use. Match entities by their rdfs:label. "
           "Medals are individuals (oly:GoldMedal/oly:SilverMedal/oly:BronzeMedal), so to count "
           "gold medals COUNT a bound variable such as the participation, e.g. "
           "(COUNT(?part) AS ?n) WHERE { ?part oly:wonMedal oly:GoldMedal ; ... } — never COUNT a "
           "constant/unbound variable. Use GROUP BY for per-group counts.")

    def _gen_query(self, question: str, error: str = "") -> str:
        ctx = (f"Schema:\n{self.kg.schema_text()}\n\nExample queries:\n{self.kg.examples_text()}")
        user = f"{ctx}\n\nQuestion: {question}\n"
        if error:
            user += f"\nYour previous query failed with: {error}\nReturn a corrected query."
        return _strip_fences(self.llm.complete(self.SYS, user, max_tokens=600))

    def answer(self, question: str) -> dict:
        sparql = self._gen_query(question)
        rows, valid, err = [], True, ""
        try:
            rows = self.kg.select(sparql)
        except Exception as e:  # noqa: BLE001 — retry once on failure
            sparql = self._gen_query(question, str(e).splitlines()[0])
            try:
                rows = self.kg.select(sparql)
            except Exception as e2:  # noqa: BLE001
                valid, err = False, str(e2).splitlines()[0]
        if not valid:
            return {"method": self.name, "answer": "Could not generate a valid SPARQL query.",
                    "provenance": {"sparql": sparql, "error": err}, "sparql_valid": False, "n_rows": 0}
        ctx = json.dumps(rows[:50], ensure_ascii=False)
        ans = self.llm.complete(
            "Answer the question using ONLY these SPARQL results. Be concise. "
            "If the results are empty, say no data was found.",
            f"Question: {question}\nResults (JSON): {ctx}", max_tokens=400)
        return {"method": self.name, "answer": ans, "sparql_valid": True, "n_rows": len(rows),
                "provenance": {"sparql": sparql, "n_rows": len(rows)}}


class SubgraphRAG(QAMethod):
    name = "subgraph"

    def _entities(self, question: str) -> list[str]:
        out = self.llm.complete(
            "Extract the named entities (people, countries, cities, events, sports) from the "
            'question as a JSON array of strings. Output only the JSON array.', question, max_tokens=200)
        try:
            ents = json.loads(_strip_fences(out))
            return [str(e) for e in ents][:6] if isinstance(ents, list) else []
        except Exception:  # noqa: BLE001
            return re.findall(r"[A-Z][\w'’.-]+(?:\s+[A-Z][\w'’.-]+)*", question)[:6]

    def answer(self, question: str) -> dict:
        ents = self._entities(question)
        uris, linked = [], []
        for e in ents:
            hits = self.kg.search_label(e, limit=2)
            for h in hits:
                uris.append(h["s"]); linked.append(h.get("label", e))
        facts = self.kg.subgraph(uris[:8]) if uris else []
        ctx = "\n".join(facts[:120]) or "(no matching entities found in the graph)"
        ans = self.llm.complete(
            "Answer the question using ONLY these knowledge-graph facts. Be concise; "
            "if the facts don't contain the answer, say so.",
            f"Question: {question}\n\nFacts:\n{ctx}", max_tokens=400)
        return {"method": self.name, "answer": ans,
                "provenance": {"entities": linked, "n_facts": len(facts)}}


class VectorRAG(QAMethod):
    name = "vector_rag"

    def __init__(self, llm=None, kg=None, top_k: int = 8):
        super().__init__(llm, kg)
        from .vector_index import VectorIndex
        self.index = VectorIndex.load()
        self.top_k = top_k

    def answer(self, question: str) -> dict:
        docs = self.index.search(question, self.top_k)
        ctx = "\n".join(f"- {d}" for d in docs) or "(no documents retrieved)"
        ans = self.llm.complete(
            "Answer the question using ONLY these retrieved facts. Be concise; "
            "if they don't contain the answer, say so.",
            f"Question: {question}\n\nRetrieved facts:\n{ctx}", max_tokens=400)
        return {"method": self.name, "answer": ans,
                "provenance": {"retrieved": docs[:5]}}


METHODS = {m.name: m for m in (LLMOnly, VectorRAG, TextToSPARQL, SubgraphRAG)}
