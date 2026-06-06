"""Deterministic URI minting + small parsers for the Olympic ETL.

Ontology terms live in the ONTOLOGY namespace (oly:); instances (the ABox) live in a separate
RESOURCE namespace (http://w3id.org/olympics/resource/) so the schema and data are cleanly split.
URIs are deterministic functions of stable Olympedia identifiers (athlete_id, edition_id, result_id)
or slugified names, so re-running the ETL is idempotent and entities dedupe naturally.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from rdflib import Literal, Namespace, URIRef, XSD

OLY = Namespace("http://w3id.org/olympics/ontology#")
RES = Namespace("http://w3id.org/olympics/resource/")

MEDAL = {"gold": OLY.GoldMedal, "silver": OLY.SilverMedal, "bronze": OLY.BronzeMedal}
_MONTHS = {m.lower(): i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], start=1)}


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9]+", "-", text.strip().lower())
    return text.strip("-") or "unknown"


# --- URI minters ---------------------------------------------------------------
def athlete(aid: str) -> URIRef: return RES[f"athlete/{aid}"]
def games(eid: str) -> URIRef: return RES[f"games/{eid}"]
def event(rid: str) -> URIRef: return RES[f"event/{rid}"]
def city(name: str) -> URIRef: return RES[f"city/{slug(name)}"]
def country(name: str) -> URIRef: return RES[f"country/{slug(name)}"]
def noc(code: str) -> URIRef: return RES[f"noc/{code.strip().upper()}"]
def sport(name: str) -> URIRef: return RES[f"sport/{slug(name)}"]
def participation(rid: str, aid: str) -> URIRef: return RES[f"participation/{rid}-{aid}"]
def team(rid: str, code: str) -> URIRef: return RES[f"team/{rid}-{code.strip().upper()}"]
def medal_tally(eid: str, code: str) -> URIRef: return RES[f"tally/{eid}-{code.strip().upper()}"]


def medal_individual(value: str):
    return MEDAL.get((value or "").strip().lower())


# --- parsers -------------------------------------------------------------------
def clean(text: str) -> str:
    """Collapse whitespace so long text literals are safe N-Triples on one line."""
    return re.sub(r"\s+", " ", (text or "").strip())


def decimal(value: str):
    m = re.search(r"\d+(?:\.\d+)?", value or "")
    if not m:
        return None
    try:
        return Literal(Decimal(m.group()), datatype=XSD.decimal)
    except InvalidOperation:
        return None


def date_dmy(text: str):
    """Parse 'D Month YYYY' (optionally followed by ' in <place>') -> xsd:date;
    fall back to a bare 4-digit year -> xsd:gYear; else None."""
    if not text:
        return None
    m = re.match(r"\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text)
    if m and m.group(2).lower() in _MONTHS:
        d, mon, y = int(m.group(1)), _MONTHS[m.group(2).lower()], int(m.group(3))
        return Literal(f"{y:04d}-{mon:02d}-{d:02d}", datatype=XSD.date)
    y = re.search(r"\b(\d{4})\b", text)
    return Literal(f"{int(y.group(1)):04d}", datatype=XSD.gYear) if y else None


def date_dm_year(day_month: str, year: str):
    """Combine a 'D Month' string with a separate year column -> xsd:date."""
    if not day_month or not year:
        return None
    m = re.match(r"\s*(\d{1,2})\s+([A-Za-z]+)", day_month)
    if m and m.group(2).lower() in _MONTHS and year.strip().isdigit():
        return Literal(f"{int(year):04d}-{_MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}",
                       datatype=XSD.date)
    return None


def season_of(edition: str):
    return OLY.Winter if "winter" in (edition or "").lower() else OLY.Summer
