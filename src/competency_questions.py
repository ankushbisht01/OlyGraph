#!/usr/bin/env python3
"""Competency Questions (CQs) for the Olympic ontology — single source of truth.

A competency question is a question the ontology *must* be able to answer (Grüninger & Fox,
1995). Each CQ is paired with a SPARQL formalisation. `src/cq_coverage.py` uses these to measure:
  * expressivity coverage  — does the ontology vocabulary suffice to phrase the query? (pre-data)
  * answerability coverage — does the populated KG return a non-empty answer?      (post-data)

Categories mirror the QA evaluation benchmark: factual, aggregation, multi-hop, temporal.
SPARQL uses concrete example constants so the queries are runnable as-is.
"""
from __future__ import annotations

PREFIXES = """PREFIX oly:  <http://w3id.org/olympics/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX owl:  <http://www.w3.org/2002/07/owl#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
"""

COMPETENCY_QUESTIONS: list[dict] = [
    # ---------------- factual ----------------
    {"id": "CQ01", "category": "factual",
     "question": "Who won the gold medal in the men's 100 metres at the 2012 Summer Olympics?",
     "sparql": """SELECT ?athleteName WHERE {
  ?games oly:year "2012"^^xsd:gYear ; oly:season oly:Summer .
  ?event oly:eventAtGames ?games ; rdfs:label ?evLabel .
  FILTER(CONTAINS(LCASE(?evLabel), "100 metres"))
  ?part oly:participationEvent ?event ; oly:wonMedal oly:GoldMedal ;
        oly:participationAthlete ?ath .
  ?ath rdfs:label ?athleteName .
}"""},
    {"id": "CQ02", "category": "factual",
     "question": "What is the height, sex and birth date of a given athlete?",
     "sparql": """SELECT ?name ?sex ?heightCm ?birthDate WHERE {
  ?ath a oly:Athlete ; rdfs:label ?name .
  OPTIONAL { ?ath oly:sex ?sex }
  OPTIONAL { ?ath oly:heightCm ?heightCm }
  OPTIONAL { ?ath oly:birthDate ?birthDate }
}"""},
    {"id": "CQ03", "category": "factual",
     "question": "Which city (and country) hosted a given edition of the Games?",
     "sparql": """SELECT ?gamesLabel ?cityName ?countryName WHERE {
  ?games a oly:OlympicGames ; rdfs:label ?gamesLabel ;
         oly:hostCity ?city .
  ?city rdfs:label ?cityName ; oly:locatedInCountry ?country .
  ?country rdfs:label ?countryName .
}"""},

    # ---------------- aggregation ----------------
    {"id": "CQ04", "category": "aggregation",
     "question": "How many gold medals has each National Olympic Committee won in total?",
     "sparql": """SELECT ?nocCode (COUNT(?part) AS ?golds) WHERE {
  ?part oly:wonMedal oly:GoldMedal ; oly:participationNOC ?noc .
  ?noc oly:nocCode ?nocCode .
} GROUP BY ?nocCode ORDER BY DESC(?golds)"""},
    {"id": "CQ05", "category": "aggregation",
     "question": "Which country won the most total medals at a given edition of the Games?",
     "sparql": """SELECT ?nocCode (COUNT(?part) AS ?medals) WHERE {
  ?games oly:year "2008"^^xsd:gYear ; oly:season oly:Summer .
  ?part oly:participationGames ?games ; oly:wonMedal ?m ; oly:participationNOC ?noc .
  ?noc oly:nocCode ?nocCode .
} GROUP BY ?nocCode ORDER BY DESC(?medals) LIMIT 1"""},
    {"id": "CQ06", "category": "aggregation",
     "question": "How many distinct athletes have competed in a given sport?",
     "sparql": """SELECT ?sportLabel (COUNT(DISTINCT ?ath) AS ?athletes) WHERE {
  ?event oly:eventSport ?sport . ?sport rdfs:label ?sportLabel .
  ?part oly:participationEvent ?event ; oly:participationAthlete ?ath .
} GROUP BY ?sportLabel"""},

    # ---------------- multi-hop ----------------
    {"id": "CQ07", "category": "multi-hop",
     "question": "Which athletes won a medal while representing the host country of the Games they competed at?",
     "sparql": """SELECT ?athleteName ?year WHERE {
  ?games oly:year ?year ; oly:hostCity/oly:locatedInCountry ?host .
  ?part oly:participationGames ?games ;
        oly:participationNOC/oly:representsCountry ?host ;
        oly:wonMedal ?medal ; oly:participationAthlete ?ath .
  ?ath rdfs:label ?athleteName .
}"""},
    {"id": "CQ08", "category": "multi-hop",
     "question": "In which sports did a given athlete win medals across their career?",
     "sparql": """SELECT DISTINCT ?athleteName ?sportLabel WHERE {
  ?part oly:participationAthlete ?ath ; oly:wonMedal ?medal ;
        oly:participationEvent/oly:eventSport ?sport .
  ?ath rdfs:label ?athleteName . ?sport rdfs:label ?sportLabel .
}"""},
    {"id": "CQ09", "category": "multi-hop",
     "question": "Which countries have won gold medals in both Summer and Winter Games?",
     "sparql": """SELECT DISTINCT ?countryName WHERE {
  ?ps oly:wonMedal oly:GoldMedal ; oly:participationNOC/oly:representsCountry ?c ;
      oly:participationGames/oly:season oly:Summer .
  ?pw oly:wonMedal oly:GoldMedal ; oly:participationNOC/oly:representsCountry ?c ;
      oly:participationGames/oly:season oly:Winter .
  ?c rdfs:label ?countryName .
}"""},

    # ---------------- temporal ----------------
    {"id": "CQ10", "category": "temporal",
     "question": "Over how many distinct editions of the Games did a given athlete win medals (career span)?",
     "sparql": """SELECT ?athleteName (COUNT(DISTINCT ?games) AS ?editions)
       (MIN(?year) AS ?first) (MAX(?year) AS ?last) WHERE {
  ?part oly:participationAthlete ?ath ; oly:wonMedal ?medal ;
        oly:participationGames ?games .
  ?games oly:year ?year . ?ath rdfs:label ?athleteName .
} GROUP BY ?athleteName"""},
    {"id": "CQ11", "category": "temporal",
     "question": "How did a country's gold-medal count change per decade?",
     "sparql": """SELECT ?decade (COUNT(?part) AS ?golds) WHERE {
  ?part oly:wonMedal oly:GoldMedal ; oly:participationNOC ?noc ;
        oly:participationGames/oly:year ?year .
  ?noc oly:nocCode "USA" .
  BIND(FLOOR(YEAR(?year)/10)*10 AS ?decade)
} GROUP BY ?decade ORDER BY ?decade"""},
    {"id": "CQ12", "category": "temporal",
     "question": "Which athletes competed in the same event at two consecutive editions of the Games?",
     "sparql": """SELECT DISTINCT ?athleteName WHERE {
  ?p1 oly:participationAthlete ?ath ; oly:participationEvent ?e1 ;
      oly:participationGames/oly:year ?y1 .
  ?p2 oly:participationAthlete ?ath ; oly:participationEvent ?e2 ;
      oly:participationGames/oly:year ?y2 .
  ?e1 rdfs:label ?lab . ?e2 rdfs:label ?lab .
  FILTER(YEAR(?y2) = YEAR(?y1) + 4)
  ?ath rdfs:label ?athleteName .
}"""},
]


def full_query(cq: dict) -> str:
    """Return the CQ's SPARQL with the shared PREFIX block prepended."""
    return PREFIXES + "\n" + cq["sparql"]
