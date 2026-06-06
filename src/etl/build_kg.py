#!/usr/bin/env python3
"""Build the Olympic RDF knowledge graph from the Olympedia CSVs (Phase 2).

Maps the six source files to triples conforming to the ontology and streams them to N-Triples
(memory-safe at ~316k participation rows). The central entity is the n-ary oly:Participation,
keyed by (result_id, athlete_id); events are keyed by result_id (the PK shared by
Olympic_Results and Olympic_Athlete_Event_Results).

Usage:
    ./.venv/bin/python src/etl/build_kg.py                       # full KG -> data/rdf/olympics.nt
    ./.venv/bin/python src/etl/build_kg.py --limit-editions 2    # small sample for fast validation
    ./.venv/bin/python src/etl/build_kg.py --out data/rdf/sample.nt --limit-editions 2
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from rdflib import Literal, URIRef, XSD
from rdflib.namespace import DCTERMS, RDF, RDFS

sys.path.insert(0, str(Path(__file__).resolve().parent))
import uri_utils as U  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
OLY = U.OLY


class Writer:
    """Streaming N-Triples writer with one-time emission of shared entities."""

    def __init__(self, fh):
        self.fh = fh
        self.n = 0
        self.seen: dict[str, set] = {}

    def t(self, s, p, o) -> None:
        self.fh.write(f"{s.n3()} {p.n3()} {o.n3()} .\n")
        self.n += 1

    def once(self, bucket: str, key) -> bool:
        """Return True the first time `key` is seen in `bucket` (for dedup)."""
        s = self.seen.setdefault(bucket, set())
        if key in s:
            return False
        s.add(key)
        return True

    # -- shared entity helpers --
    def ensure_athlete(self, aid: str, name: str = ""):
        u = U.athlete(aid)
        if self.once("athlete", aid):
            self.t(u, RDF.type, OLY.Athlete)
            self.t(u, RDFS.label, Literal(U.clean(name) or aid))
        return u

    def ensure_country(self, name: str):
        u = U.country(name)
        if name and self.once("country", str(u)):
            self.t(u, RDF.type, OLY.Country)
            self.t(u, RDFS.label, Literal(U.clean(name)))
        return u

    def ensure_noc(self, code: str, country_name: str = ""):
        u = U.noc(code)
        if code and self.once("noc", str(u)):
            self.t(u, RDF.type, OLY.NOC)
            self.t(u, OLY.nocCode, Literal(code.strip().upper()))
            self.t(u, RDFS.label, Literal(U.clean(country_name) or code.strip().upper()))
            if country_name:
                self.t(u, OLY.representsCountry, self.ensure_country(country_name))
        return u

    def ensure_city(self, name: str, country_name: str = ""):
        u = U.city(name)
        if name and self.once("city", str(u)):
            self.t(u, RDF.type, OLY.City)
            self.t(u, RDFS.label, Literal(U.clean(name)))
            if country_name:
                self.t(u, OLY.locatedInCountry, self.ensure_country(country_name))
        return u

    def ensure_sport(self, name: str):
        u = U.sport(name)
        if name and self.once("sport", str(u)):
            self.t(u, RDF.type, OLY.Sport)
            self.t(u, RDFS.label, Literal(U.clean(name)))
        return u

    def ensure_event(self, rid: str, label: str, sport: str, edition_id: str):
        u = U.event(rid)
        if self.once("event", str(u)):
            self.t(u, RDF.type, OLY.Event)
            if label:
                self.t(u, RDFS.label, Literal(U.clean(label)))
            if sport:
                self.t(u, OLY.eventSport, self.ensure_sport(sport))
            if edition_id:
                self.t(u, OLY.eventAtGames, U.games(edition_id))
        return u


def read(name: str) -> pd.DataFrame:
    return pd.read_csv(RAW / name, dtype=str, keep_default_na=False)


def build(out_path: Path, limit_editions: int | None) -> dict:
    games_df = read("Olympics_Games.csv")
    if limit_editions:
        keep = (games_df.sort_values(["year", "edition_id"]).head(limit_editions)["edition_id"])
        allowed = set(keep)
    else:
        allowed = None

    countries_df = read("Olympics_Country.csv")
    tally_df = read("Olympic_Games_Medal_Tally.csv")
    # noc -> country-name lookup, from both the country file and the tally file
    noc2country = dict(zip(countries_df["noc"], countries_df["country"]))
    noc2country.update(dict(zip(tally_df["country_noc"], tally_df["country"])))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        w = Writer(fh)

        # 1. Countries + NOCs
        for noc_code, cname in zip(countries_df["noc"], countries_df["country"]):
            w.ensure_noc(noc_code, cname)

        # 2. Games editions
        for r in games_df.itertuples(index=False):
            if allowed is not None and r.edition_id not in allowed:
                continue
            g = U.games(r.edition_id)
            w.t(g, RDF.type, OLY.OlympicGames)
            w.t(g, RDFS.label, Literal(U.clean(r.edition)))
            if r.year.strip().isdigit():
                w.t(g, OLY.year, Literal(f"{int(r.year):04d}", datatype=XSD.gYear))
            w.t(g, OLY.season, U.season_of(r.edition))
            if r.city:
                w.t(g, OLY.hostCity, w.ensure_city(r.city, noc2country.get(r.country_noc, "")))
            sd = U.date_dm_year(r.start_date, r.year)
            ed = U.date_dm_year(r.end_date, r.year)
            if sd:
                w.t(g, OLY.startDate, sd)
            if ed:
                w.t(g, OLY.endDate, ed)

        # 3. Medal tallies
        for r in tally_df.itertuples(index=False):
            if allowed is not None and r.edition_id not in allowed:
                continue
            u = U.medal_tally(r.edition_id, r.country_noc)
            w.t(u, RDF.type, OLY.MedalTally)
            w.t(u, RDFS.label, Literal(f"{U.clean(r.country)} medal tally — {U.clean(r.edition)}"))
            w.t(u, OLY.tallyGames, U.games(r.edition_id))
            w.t(u, OLY.tallyNOC, w.ensure_noc(r.country_noc, r.country))
            for col, prop in (("gold", OLY.goldCount), ("silver", OLY.silverCount),
                              ("bronze", OLY.bronzeCount), ("total", OLY.totalCount)):
                v = getattr(r, col)
                if v.strip().isdigit():
                    w.t(u, prop, Literal(int(v), datatype=XSD.nonNegativeInteger))

        # 4. Events (authoritative metadata from Olympic_Results)
        for r in read("Olympic_Results.csv").itertuples(index=False):
            if allowed is not None and r.edition_id not in allowed:
                continue
            u = w.ensure_event(r.result_id, r.event_title, r.sport, r.edition_id)
            if r.result_format:
                w.t(u, OLY.resultFormat, Literal(U.clean(r.result_format)))
            if r.result_description:
                w.t(u, DCTERMS.description, Literal(U.clean(r.result_description)))

        # 5. Participations (the core) + teams, from Olympic_Athlete_Event_Results
        participants: set[str] = set()
        n_part = 0
        er = read("Olympic_Athlete_Event_Results.csv")
        for r in er.itertuples(index=False):
            if allowed is not None and r.edition_id not in allowed:
                continue
            # one participation per athlete per event (first row wins); the ~0.8% of rows that
            # repeat a (result_id, athlete_id) are exact duplicates or alternate-NOC records.
            if not w.once("participation_key", (r.result_id, r.athlete_id)):
                continue
            participants.add(r.athlete_id)
            ev = w.ensure_event(r.result_id, r.event, r.sport, r.edition_id)
            if w.once("event_team", r.result_id):
                w.t(ev, OLY.isTeamEvent, Literal(r.isTeamSport.strip().lower() == "true",
                                                 datatype=XSD.boolean))
            p = U.participation(r.result_id, r.athlete_id)
            n_part += 1
            w.t(p, RDF.type, OLY.Participation)
            w.t(p, OLY.participationAthlete, w.ensure_athlete(r.athlete_id, r.athlete))
            w.t(p, OLY.participationEvent, ev)
            w.t(p, OLY.participationGames, U.games(r.edition_id))
            if r.country_noc:
                w.t(p, OLY.participationNOC, w.ensure_noc(r.country_noc,
                                                          noc2country.get(r.country_noc, "")))
            medal = U.medal_individual(r.medal)
            if medal:
                w.t(p, OLY.wonMedal, medal)
            if r.pos:
                w.t(p, OLY.rank, Literal(U.clean(r.pos)))
            # team modelling for team events
            if r.isTeamSport.strip().lower() == "true" and r.country_noc:
                tm = U.team(r.result_id, r.country_noc)
                if w.once("team", str(tm)):
                    w.t(tm, RDF.type, OLY.Team)
                    w.t(tm, OLY.teamEvent, ev)
                    w.t(tm, OLY.teamNOC, U.noc(r.country_noc))
                w.t(p, OLY.participationTeam, tm)
                if w.once("team_member", (str(tm), r.athlete_id)):
                    w.t(tm, OLY.teamMember, U.athlete(r.athlete_id))

        # 6. Athlete biographies
        n_ath = 0
        bio = read("Olympic_Athlete_Bio.csv")
        for r in bio.itertuples(index=False):
            if allowed is not None and r.athlete_id not in participants:
                continue
            n_ath += 1
            a = w.ensure_athlete(r.athlete_id, r.name)
            if r.sex in ("Male", "Female"):
                w.t(a, OLY.sex, Literal(r.sex))
            bd = U.date_dmy(r.born)
            if bd:
                w.t(a, OLY.birthDate, bd)
            for val, prop in ((U.decimal(r.height), OLY.heightCm),
                              (U.decimal(r.weight), OLY.weightKg)):
                if val:
                    w.t(a, prop, val)
            if r.country:
                w.t(a, OLY.nationality, w.ensure_country(r.country))
            if r.description:
                w.t(a, DCTERMS.description, Literal(U.clean(r.description)))

        return {"triples": w.n, "athletes": n_ath, "participations": n_part,
                **{k: len(v) for k, v in w.seen.items()
                   if k in ("event", "sport", "noc", "country", "city", "team")}}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data" / "rdf" / "olympics.nt"))
    ap.add_argument("--limit-editions", type=int, default=None)
    args = ap.parse_args(argv)

    out = Path(args.out)
    print(f"Building KG -> {out}  (limit_editions={args.limit_editions})")
    stats = build(out, args.limit_editions)
    size_mb = out.stat().st_size / 1e6
    print(f"  triples: {stats['triples']:,}   file: {size_mb:.1f} MB")
    print("  entities: " + "  ".join(
        f"{k}={stats[k]:,}" for k in
        ("athletes", "participations", "event", "sport", "noc", "country", "city", "team")
        if k in stats))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
