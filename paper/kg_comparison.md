# Knowledge-graph comparison — OlyGraph vs a peer Olympic KG

**Purpose.** The data-level counterpart of the ontology comparison: objective, reproducible metrics
that place the **OlyGraph** knowledge graph against another KG. We compare against the
[wallscope **olympics-rdf**](https://github.com/wallscope/olympics-rdf) dataset — a same-domain
(120 years of Olympic data) RDF KG — for an apples-to-apples contrast.

Metrics follow **LODStats** statistical criteria (Auer et al.) and Linked-Data quality dimensions
from **Zaveri et al. (2016)** (size, schema usage, interlinking, typing/completeness); they are
computed by streaming N-Triples with `src/kg_metrics.py` (raw table: [`kg_metrics.md`](kg_metrics.md)).

## Metrics

| Metric | **OlyGraph** | wallscope | Dimension |
|---|---|---|---|
| triples | **3,357,401** | 1,781,625 | size |
| distinct subjects (entities) | **504,128** | 406,700 | size |
| distinct predicates | **37** | 16 | schema richness |
| distinct object URIs | 187,577 | 136,853 | size |
| distinct classes | 10 | 8 | schema richness |
| vocabularies used (pred ns) | 5 | 6 | schema |
| literal triples | 1,083,821 | 519,979 | size |
| literal ratio | 0.323 | 0.292 | structure |
| avg out-degree | **6.66** | 4.38 | richness (detail per entity) |
| max out-degree | 176 | 161 | structure |
| **typed-subject ratio** | **1.000** | 0.336 | completeness / consistency |
| **owl:sameAs links** | **376** | 0 | interlinking (LOD) |
| sameAs per entity | 0.0007 | 0.0 | interlinking |
| **interlinked namespaces** | **1 (Wikidata)** | 0 | interlinking |

## Interpretation (for the paper)

1. **Larger and denser.** OlyGraph has ~1.9× the triples (3.36M vs 1.78M) and a higher average
   out-degree (6.66 vs 4.38) — i.e. each entity is described with more facts — over a comparable
   entity count, reflecting the richer n-ary `Participation` modelling.

2. **Complete, consistent typing.** **Every** OlyGraph subject carries an `rdf:type`
   (typed-subject ratio 1.000); in the peer KG only ~34% of subjects are typed. Full typing is what
   makes class-based SPARQL, SHACL validation and reasoning reliable — a concrete *completeness* and
   *consistency* advantage (Zaveri dimensions).

3. **Interlinked Linked Open Data vs an island.** OlyGraph carries 376 `owl:sameAs` links into
   **Wikidata** (via exact IDs P984/P8286); the peer KG has **no** external identity links
   (interlinking degree 0). This is the decisive LOD/*interlinking* differentiator and is what lets
   downstream agents pivot from OlyGraph to the wider LOD cloud.

4. **Richer relational schema.** 37 distinct predicates and 10 classes vs 16 / 8 — more relationship
   types to query and reason over (mirrors the high ontology Relationship Richness, 0.719).

**Headline:** OlyGraph is larger, more densely described, fully typed, and the only one of the two
that is interlinked to the LOD cloud.

## Complementary quality signals (OlyGraph)
These go beyond raw statistics and are not computable for the peer (they need OlyGraph's shapes/CQs):
- **SHACL conformance:** conforms, 0 violations ([`shacl_report.md`](shacl_report.md)) — *consistency*.
- **Competency-question answerability:** 12/12 against the live endpoint — *relevancy/coverage*.
- **Correctness spot-checks** vs reality (USA top golds; Phelps 28 medals) — *accuracy*.

## Methodology & caveats
- Computed by streaming N-Triples (LODStats-style). A KG may span several files; OlyGraph =
  `olympics.nt` + `sameas.nt`.
- Reproduce:
  ```bash
  # peer KG (322 MB unzipped) into data/external/ :
  curl -sL https://raw.githubusercontent.com/wallscope/olympics-rdf/master/data/olympics-nt-nodup.zip -o /tmp/w.zip
  unzip -o /tmp/w.zip -d data/external && mv data/external/olympics.nt data/external/wallscope-olympics.nt
  ./.venv/bin/python src/kg_metrics.py "OlyGraph:data/rdf/olympics.nt,data/rdf/sameas.nt" \
                                       "wallscope:data/external/wallscope-olympics.nt"
  ```
- Counts depend on each KG's modelling choices (e.g. the peer uses DBpedia/FOAF vocab and reifies
  results differently), so treat metrics as *profile* indicators, not a single quality score.
- For a full audited score one could run **Luzzu** (Debattista et al.) or **KGHeartBeat**, which
  implement the Zaveri metric suite; the indicators above cover the dimensions most relevant here.
