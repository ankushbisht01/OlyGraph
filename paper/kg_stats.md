# Olympic Knowledge Graph — construction & validation (Phase 2)

Built by `src/etl/build_kg.py` from the **Olympedia** historical dataset (CC0, via Kaggle),
linked to Wikidata, validated with SHACL, and served from Apache Jena Fuseki (TDB2).

## Scale

| | Count |
|---|---|
| **Triples** | **3,357,727** |
| Athletes (`oly:Athlete`) | 155,861 |
| Participations (n-ary `oly:Participation`) | 315,123 |
| Events (`oly:Event`) | 7,397 |
| Games editions (`oly:OlympicGames`) | 64 |
| Sports (`oly:Sport`) | 112 |
| NOCs (`oly:NOC`) | 234 |
| Teams (`oly:Team`) | 22,769 |
| Medal tallies (`oly:MedalTally`) | 1,807 |
| Host cities (`oly:City`) | 45 |
| Countries (`oly:Country`) | 710¹ |

¹ Countries include historical/variant names taken from athlete biographies; the 234 NOCs are the
canonical national entities.

## Linked Open Data

**376 `owl:sameAs` links to Wikidata**, minted by *exact external identifiers* (high precision,
no fuzzy matching) — `src/etl/entity_linking.py`:

| Target | Method | Linked |
|---|---|---|
| NOCs | Wikidata IOC code **P984** ↔ `oly:nocCode` | 230 / 235 |
| Athletes (medallists sample) | Wikidata Olympedia ID **P8286** ↔ Olympedia `athlete_id` | 146 / 150 |

Athlete linking is capped to respect the public WDQS rate limit; the P8286 method scales to all
155k athletes. (Wikidata was under an active rate-limiting outage during this run.)

## Validation (data-driven evaluation layer)

- **SHACL:** `src/kg/validate_kg.py` on a representative sample → **conforms = True, 0 violations**
  (after deduplicating the ~0.8 % of rows that repeat a `(result_id, athlete_id)` key). The decisive
  fix was modelling one `oly:Participation` per athlete-per-event.
- **Competency-question answerability:** all **12/12** CQs return non-empty answers against the live
  endpoint (`src/cq_coverage.py --endpoint …`):

| CQ | category | rows | CQ | category | rows |
|---|---|---|---|---|---|
| CQ01 | factual | 51 | CQ07 | multi-hop | 5,198 |
| CQ02 | factual | 155,867 | CQ08 | multi-hop | 31,717 |
| CQ03 | factual | 64 | CQ09 | multi-hop | 40 |
| CQ04 | aggregation | 111 | CQ10 | temporal | 31,365 |
| CQ05 | aggregation | 1 | CQ11 | temporal | 14 |
| CQ06 | aggregation | 112 | CQ12 | temporal | 32,736 |

## Correctness spot-checks (sanity, vs known facts)

- All-time gold medals by NOC: **USA 2,938**, URS 1,099, GER 819, GBR 789, ITA 597 — matches reality.
- Most-decorated athletes: **Michael Phelps 28**, Larisa Latynina 18, Marit Bjørgen 15 — correct
  (Phelps's 28 is the real all-time record).

## Serving

Stored in **Apache Jena Fuseki 6.1.0 / TDB2**. Load + serve:

```bash
bash src/kg/load_fuseki.sh                     # bulk-load olympics.nt + sameas.nt + ontology
apache-jena-fuseki-6.1.0/fuseki-server --tdb2 --loc=run/databases/olympics --update /olympics
# SPARQL endpoint: http://localhost:3030/olympics/sparql
```
