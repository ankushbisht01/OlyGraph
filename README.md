# OlyGraph — Olympic Knowledge Graph → KG-Enhanced RAG

**OlyGraph** is an Olympic **Linked Open Data** knowledge graph, governed by a custom **ontology**
(the OlyGraph ontology), used to power a **knowledge-graph-enhanced RAG** application. Research goal:
a paper on *using knowledge graphs for LLM knowledge enhancement*, with Olympic data as the case study.

## Project status

| Phase | Deliverable | Status |
|------|-------------|--------|
| 0 | Scaffolding + environment | ✅ |
| 1 | **Ontology** + SHACL shapes + validation + OntoQA metrics + competency-question coverage | ✅ |
| 2 | KG construction (3.36M triples) + Wikidata linking + SHACL + Fuseki | ✅ |
| 3 | KG-RAG methods (LLM-only, vector-RAG, text-to-SPARQL, subgraph) | ⬜ |
| 4 | Benchmark + evaluation + paper assets | ⬜ |

## Layout

```
ontology/      olympics-ontology.ttl, shapes.ttl, docs/   ← the ontology (Phase 1)
data/raw/      Olympedia CSVs (downloaded, git-ignored)
data/rdf/      generated RDF dump (olympics.ttl / .nt)
src/etl/       CSV → RDF mappers + Wikidata entity linking
src/kg/        load into Apache Jena Fuseki
src/rag/       the four compared QA methods
src/eval/      benchmark generation + evaluation harness
queries/       example + few-shot SPARQL
docs/          GitHub Pages site for the ontology (HTML + serializations)
deploy/        Dockerfile + compose + w3id .htaccess + DEPLOY-*.md guides
notebooks/     exploration
paper/         figures, tables, reproducibility notes
```

## Setup

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
```

Phase 0/1 only need `rdflib`, `pyshacl`, `owlrl` (all pure-Python — **no Java required**).

### Validate the ontology

```bash
./.venv/bin/python src/validate_ontology.py
```

### Evaluate the ontology (objective metrics for the paper)

```bash
./.venv/bin/python src/ontology_metrics.py            # OntoQA structural metrics → paper/ontology_metrics.{md,csv}
./.venv/bin/python src/oops_scan.py                  # OOPS! pitfall scan (web service) → paper/oops_report.md
./.venv/bin/python src/cq_coverage.py                # competency-question expressivity coverage
./.venv/bin/python src/cq_coverage.py --data data/rdf/olympics.ttl   # answerability (after Phase 2)

# Comparison vs reference vocabularies (BBC Sport, DBpedia, schema.org, FOAF):
./.venv/bin/python src/fetch_reference_ontologies.py   # → ontology/external/
./.venv/bin/python src/ontology_metrics.py ontology/olympics-ontology.ttl ontology/external/*.ttl ontology/external/*.owl ontology/external/*.rdf
```

The comparison results and their interpretation are written up in
[`paper/ontology_comparison.md`](paper/ontology_comparison.md). Headline: our ontology matches/exceeds
established domain vocabularies on **Relationship Richness (0.719)** while being far more logically
rigorous (**100% class disjointness**, complete domain/range typing) and the only one that is natively
**Linked-Open-Data-ready** (`owl:sameAs` links to Wikidata).

Evaluation follows the standard layered approach (Brank et al. survey): **structural metrics**
(OntoQA richness — Tartir et al.), **logical consistency** (reasoner), **pitfalls** (OOPS!),
**competency-question coverage** (Grüninger & Fox), **SHACL** + **linkage/FAIR** on the populated
KG, and ultimately **task-based** evaluation (downstream KG-RAG accuracy). See
[`ontology/competency-questions.md`](ontology/competency-questions.md).

Current numbers — Relationship Richness **0.719**, Attribute Richness **1.25**, **12/12** classes
disjoint, **3** external vocabularies reused, CQ expressivity coverage **100% (12/12)**. The flat
internal hierarchy (IR ≈ 0, depth 1) is *by design*: the ontology leans on reused schema.org/FOAF
superclasses rather than re-inventing a taxonomy — an interoperability strength, not a gap.

## Phase 2 — build & serve the knowledge graph

End-to-end (results written up in [`paper/kg_stats.md`](paper/kg_stats.md)):

```bash
# 1. data (needs a configured Kaggle token ~/.kaggle/kaggle.json)
kaggle datasets download -d josephcheng123456/olympic-historical-dataset-from-olympediaorg -p data/raw --unzip

# 2. CSV -> RDF  (3.36M triples -> data/rdf/olympics.nt, ~11s)
./.venv/bin/python src/etl/build_kg.py
./.venv/bin/python src/etl/build_kg.py --limit-editions 4 --out data/rdf/sample.nt   # fast sample

# 3. Wikidata owl:sameAs links (P984 NOCs, P8286 athletes) -> data/rdf/sameas.nt
./.venv/bin/python src/etl/entity_linking.py --athletes 600

# 4. SHACL validation on the generated data (data-driven layer)
./.venv/bin/python src/kg/validate_kg.py data/rdf/sample.nt        # conforms = True

# 5. load into Fuseki (Apache Jena 6.1.0, TDB2) and serve  — needs Java 17+
bash src/kg/load_fuseki.sh
apache-jena-fuseki-6.1.0/fuseki-server --tdb2 --loc=run/databases/olympics --update /olympics
#   SPARQL endpoint: http://localhost:3030/olympics/sparql

# 6. competency-question answerability against the live KG  -> 12/12
./.venv/bin/python src/cq_coverage.py --endpoint http://localhost:3030/olympics/sparql
```

KG facts: **3,357,727 triples**, 155,861 athletes, 315,123 participations, 7,397 events, 64 Games
editions, 234 NOCs, 22,769 teams; **376 `owl:sameAs`** links to Wikidata; SHACL-conformant;
all 12 competency questions answerable. Sanity-checked vs reality (USA leads golds; Phelps 28 medals).

**Cross-KG comparison** (LODStats stats + Zaveri quality dimensions): `src/kg_metrics.py` profiles
one or more KGs side-by-side. Vs the same-domain wallscope Olympic KG, OlyGraph is larger (3.36M vs
1.78M triples), denser (avg out-degree 6.66 vs 4.38), **100% typed** (vs 34%), and the only one
**interlinked to Wikidata** (376 `owl:sameAs` vs 0) — see [`paper/kg_comparison.md`](paper/kg_comparison.md).

## Phase 3 — OlyGraph-enhanced RAG

Four question-answering methods over a common interface ([src/rag/](src/rag/)), comparing
unstructured baselines against KG-grounded methods:

| Method | Idea | Needs |
|---|---|---|
| `llm_only` | closed-book LLM (parametric) | LLM |
| `vector_rag` | **dense-embedding** retrieval (HF sentence-transformers, `all-MiniLM-L6-v2`) over verbalized KG facts → LLM (TF-IDF fallback) | LLM + `rag_index/` |
| `text2sparql` | LLM writes SPARQL over the schema → execute on Fuseki → LLM phrases answer | LLM + endpoint |
| `subgraph` | entity-link → k-hop neighbourhood → linearize → LLM | LLM + endpoint |

**Provider-agnostic LLM** (default **Groq**, free; also OpenAI/Anthropic) via stdlib `urllib` — no SDK.
Set a key in `.env` (`cp .env.example .env`; `GROQ_API_KEY=…` from https://console.groq.com/keys).

```bash
./.venv/bin/python src/rag/vector_index.py          # build the TF-IDF index (once)
./.venv/bin/python -m src.rag.ask --all "How many Olympic gold medals has Usain Bolt won?"
./.venv/bin/python -m src.rag.ask --method text2sparql "Which country hosted the 1992 Summer Olympics?"
```

## Deployment (publish for others to query)

**Live:** ontology → https://olympic-data-knowledge-graph.vercel.app ·
KG SPARQL → https://ankush0106-olympic-kg-sparql.hf.space/olympics/sparql

All free and **no credit card** (HF Spaces/Datasets, Vercel):

- **Ontology → static site** (`docs/`, regenerate with `python src/build_ontology_docs.py`):
  deploy to **Vercel** ([`vercel.json`](vercel.json) serves `docs/` with correct RDF content types) or
  GitHub Pages. For resolvable LOD URIs, add the w3id redirect
  ([`deploy/w3id/olympics/.htaccess`](deploy/w3id/olympics/.htaccess), [`deploy/DEPLOY-ontology.md`](deploy/DEPLOY-ontology.md)).
- **KG → public SPARQL endpoint**: a Docker **Hugging Face Space** (2 vCPU / 16 GB free) —
  [`deploy/hf-space/`](deploy/hf-space/) + guide [`deploy/DEPLOY-hf.md`](deploy/DEPLOY-hf.md). The same
  HF account also hosts the **RDF dump + a DOI** (Zenodo alternative).
- **KG → self-host** anywhere with Docker: [`deploy/Dockerfile`](deploy/Dockerfile) +
  `docker compose -f deploy/docker-compose.yml up -d --build` ([`deploy/DEPLOY-kg.md`](deploy/DEPLOY-kg.md)).

The local Fuseki endpoint remains the source of truth for the RAG experiments; hosting is for sharing.

## Ontology at a glance

Namespace `oly: <http://w3id.org/olympics/ontology#>`. Reuses schema.org, FOAF, Dublin Core, W3C
Time, and SKOS; links out to **Wikidata**/**DBpedia** via `owl:sameAs`. The central modeling choice
is an **n-ary `oly:Participation`** node that ties *(athlete, event, edition)* to a result/medal —
so a medal is correctly attributed to the right Games and event. See
[`ontology/olympics-ontology.ttl`](ontology/olympics-ontology.ttl).

## License

Code: MIT. Ontology & generated KG: CC-BY-4.0. Source data © Olympedia (see their terms).
