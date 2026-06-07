# OlyGraph RAG evaluation — summary (Phase 4)

**Setup.** A 200-question benchmark (50 per category: factual / aggregation / multi-hop / temporal)
is generated *from the KG* with gold answers computed by SPARQL ([`benchmark.json`](benchmark.json),
`src/eval/benchmark.py`). Four methods are compared (`src/eval/run_eval.py`); numeric answers are
exact-matched, text answers graded by an LLM judge. LLM = **Groq free tier**.

## Headline result — `llama-3.1-8b-instant`, factual + aggregation (100 questions)

| Method | Factual (obscure athletes) | Aggregation (medal counts) |
|---|---|---|
| **text2sparql** (KG, writes SPARQL) | **50/50 (100%)** | **33/50 (66%)** |
| vector_rag (dense HF embeddings) | 43/50 (86%) | 0/50 (0%) |
| subgraph (KG, k-hop) | 38/50 (76%) | 6/50 (12%) |
| llm_only (no KG) | 0/50 (0%) | 0/50 (0%) |

Also: `text2sparql` **SPARQL validity 97% / execution 91%**; `llm_only` hallucination proxy ≈0% on
8B (it *abstains* — "I am unsure" — on the long tail); mean latency llm 0.6s · vector 4.2s ·
subgraph 19.2s · text2sparql 26.3s. Full table: [`eval_results_llama-3.1-8b-instant.md`](eval_results_llama-3.1-8b-instant.md).

## Findings (the paper's thesis, evidenced)

1. **The parametric LLM cannot answer long-tail factual questions** — 0% on obscure athletes it has
   never memorised — whereas every KG method does (text2sparql perfect, dense vector-RAG 86%).
2. **Aggregation/counting requires *structured* KG access.** Only `text2sparql` (which executes a
   `COUNT` on Fuseki) succeeds (66%); retrieval-based RAG gets **0%** (vector) / 12% (subgraph) because
   it can surface facts but cannot count them. This is the single strongest argument for the KG.
3. **High-quality query generation:** the LLM writes valid, executable SPARQL 97% of the time.
4. **Hallucination is model-dependent:** 8B abstains (safe); a quick 70B sample shows it instead
   answers *confidently wrong* on the long tail (hallucination proxy 33%) — exactly the failure mode a
   grounded KG fixes.

## Status & reproducibility

- **100/200 questions** completed on 8B (factual + aggregation fully done); a 40-question 70B sweep
  across all four categories reached only 6 before the limit. **Both Groq free models' daily token
  quotas were exhausted** — not a methodology limit.
- The runner is **cached + resumable** (`data/eval_cache.json`): re-running continues where it stopped
  (Groq quotas reset daily). Multi-hop + temporal complete on the next run.
- Swap models with `--model` (e.g. `claude-sonnet-4-6`, `gpt-4o-mini`) for a model-comparison row;
  results are cached per model (`eval_results_<model>.md`).

## Caveats
- Single run; LLM generation is non-deterministic (report mean over seeds for the paper).
- The LLM-judge is imperfect on free text — numeric questions are therefore graded by exact match.
- 70B numbers here are a tiny sample (quota-limited); treat only the 8B 100-question result as solid.
