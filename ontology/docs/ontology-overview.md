# OlyGraph — Olympic Games Ontology Overview

**Namespace:** `oly: <http://w3id.org/olympics/ontology#>`
**Version:** 0.1.0 · **License:** CC-BY-4.0

Reuses: `schema:` (schema.org), `foaf:`, `dcterms:`, `skos:`, plus `owl:sameAs` links to
**Wikidata**/**DBpedia**. The central design choice is the **n-ary `oly:Participation`** node,
which ties an athlete to an event *at a specific Games*, the NOC they represented, their rank,
and any medal — because "athlete won a medal" is only meaningful with all of that context.

## Class / relationship diagram

```mermaid
graph LR
  Athlete["oly:Athlete<br/>⊑ schema:Person"]
  Part["oly:Participation<br/>(n-ary node)"]
  Event["oly:Event<br/>⊑ schema:SportsEvent"]
  Games["oly:OlympicGames<br/>⊑ schema:SportsEvent"]
  Sport["oly:Sport"]
  Medal["oly:Medal<br/>{Gold,Silver,Bronze}"]
  NOC["oly:NOC"]
  Country["oly:Country"]
  City["oly:City"]
  Season["oly:Season<br/>{Summer,Winter}"]
  Team["oly:Team"]

  Athlete -- hasParticipation --> Part
  Part -- participationAthlete --> Athlete
  Part -- participationEvent --> Event
  Part -- participationGames --> Games
  Part -- participationNOC --> NOC
  Part -- wonMedal --> Medal
  Part -- participationTeam --> Team
  Event -- eventSport --> Sport
  Event -- eventAtGames --> Games
  Games -- hostCity --> City
  Games -- season --> Season
  City -- locatedInCountry --> Country
  NOC -- representsCountry --> Country
  Team -- teamNOC --> NOC
  Team -- teamMember --> Athlete
  Athlete -- nationality --> Country
```

## Classes (12)

| Class | Superclass (reuse) | Notes |
|-------|--------------------|-------|
| `oly:Athlete` | `schema:Person`, `foaf:Person` | a competitor |
| `oly:OlympicGames` | `schema:SportsEvent` | one edition (e.g. 2012 Summer) |
| `oly:Sport` | `skos:Concept` | e.g. Athletics |
| `oly:Event` | `schema:SportsEvent` | one competition at one edition |
| `oly:Participation` | — | **n-ary** athlete×event×games→rank/medal |
| `oly:Team` | — | team entry in a team event |
| `oly:Medal` | — | Gold / Silver / Bronze individuals → Wikidata |
| `oly:NOC` | `schema:SportsOrganization` | National Olympic Committee |
| `oly:Country` | `schema:Country` | |
| `oly:City` | `schema:City` | host cities |
| `oly:Season` | `skos:Concept` | Summer / Winter individuals |
| `oly:MedalTally` | — | per-edition per-NOC aggregate (derivable) |

All twelve are declared pairwise disjoint (`owl:AllDisjointClasses`).

## Why the n-ary Participation node?

A binary `athlete → medal` edge cannot say *which event* or *which Games* the medal belongs to, nor
*which NOC* the athlete represented (athletes switch committees over a career). Reifying each
appearance as a `oly:Participation` resource — the same pattern used by Wikidata (P1344 *participant
in* + P166 *award received*) and the wallscope Olympic RDF — keeps every medal correctly attributed
and makes multi-hop queries (e.g. "medals by host-country athletes") expressible. See
[`queries/examples.sparql`](../../queries/examples.sparql).

## Validation

`./.venv/bin/python src/validate_ontology.py` checks: Turtle syntax, structural completeness
(domain/range on every property, no dangling class refs), OWL-RL consistency (no `owl:Nothing`
members), and SHACL conformance of a valid sample plus rejection of an invalid one.
