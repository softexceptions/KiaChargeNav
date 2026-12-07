"""
Ladestation-Suche: GoingElectric und OpenChargeMap (OCM) werden parallel gefragt
und ihre Ergebnisse zusammengeführt.

Kernfunktion: find_nearest(lat, lon, heading, network, radius_km, max_radius_km)
→ findet die nächste Ladestation, die in Fahrtrichtung liegt.

Datenquellen (StationSource):
  Jede Quelle wird genau EINMAL mit dem Maximal-Radius abgefragt, alle parallel.
  Die Pools werden zu einem zusammengeführt; Stationen, die näher als
  DUPLICATE_DISTANCE_M beieinander liegen, gelten als Dublette — es bleibt der
  Eintrag der in der Liste früheren Quelle (GoingElectric vor OCM). So ergänzt OCM
  die Länder, in denen GoingElectric schwach ist (z. B. Frankreich), ohne doppelte
  Treffer zu erzeugen. Eine ausgefallene Quelle liefert einfach keinen Beitrag.

Radius-Stufen:
  radius_km ist nur der Start-Radius. Die Stufen verdoppeln sich bis zum
  Maximal-Radius (z. B. 10 → 20 → 40 → 50) und werden lokal auf dem Pool ausgewertet.

Heading-Logik (je Stufe):
  Entschieden wird in der ersten Stufe, in der überhaupt eine Station liegt.
  Innerhalb dieser Stufe haben Stationen im ±60°-Korridor der Fahrtrichtung
  Vorrang, sonst gewinnt die schlicht nächste. Der Start-Radius (von der App nach
  Geschwindigkeit gesetzt) steuert damit die Abwägung: In der Stadt (Start 10 km)
  schlägt eine Station 2 km seitlich eine 30 km voraus, auf der Autobahn
  (Start 40 km) schlägt eine Station 25 km voraus eine 8 km hinter dem Auto.
"""

import math
import os
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Protocol, Sequence

import requests

GE_API_URL  = "https://api.goingelectric.de/chargepoints/"
OCM_API_URL = "https://api.openchargemap.io/v3/poi/"

HEADING_CORRIDOR_DEG = 60
DEFAULT_MAX_RADIUS_KM = 50.0
DUPLICATE_DISTANCE_M = 150
# Gesamtzeit, die find_nearest auf die Quellen wartet. Was danach noch fehlt,
# zählt nicht — eine hängende Quelle (DNS, Server) bremst die Suche im Auto nicht aus.
SOURCE_DEADLINE_S = 2.0

# Keyword → exakter GoingElectric-Netzwerkname
GE_NETWORK_MAP: dict[str, str] = {
    "shell":    "Shell Recharge",
    "ionity":   "IONITY",
    "enbw":     "EnBW",
    "aral":     "Aral pulse",
    "ewe":      "EWE Go",
    "fastned":  "Fastned",
    "allego":   "allego",
    "tesla":    "Tesla Supercharger",
    "aldi":     "ALDI Süd",
    "lidl":     "Lidl",
    "maingau":  "Maingau Energie",
    "mer":      "Mer",
    "electra":  "Electra",
}

# Keyword → OCM-Betreiber-IDs. Mit IDs filtert OCM serverseitig (und maxresults gilt
# nur für diese Betreiber); ohne Eintrag wird lokal per Teilstring auf den Titel
# gefiltert (Maingau: in OCM nicht als Betreiber geführt).
# IDs am 2026-12-07 per /v3/referencedata geprüft und live gegengetestet.
OCM_OPERATOR_IDS: dict[str, tuple[int, ...]] = {
    "electra": (3489,),        # go-electra.com — NICHT „Electra (EG)“ 3883 / „L'electra (ES)“ 3770
    "ionity":  (3299,),
    "enbw":    (86,),          # „EnBW (D)“
    "aral":    (3455,),        # „Aral pulse“
    "fastned": (74,),
    "allego":  (103,),         # „Allego BV“
    "lidl":    (38,),
    "mer":     (3492,),
    "aldi":    (3464,),        # „ALDI SÜD (DE)“
    "ewe":     (127, 125),     # „EWE“, „SWB / EWE“ — NICHT „Elsewedy Plug (EG)“ 3802
    "tesla":   (3534,),        # „Tesla (including non-tesla)“ — NICHT 23 „Tesla-only“, dort lädt kein Kia
    "shell":   (156, 47, 157, 3709, 3392, 3508),  # Shell Recharge DE, NL, BE, FR, UK, ES
}


@dataclass
class ChargingStation:
    name: str
    address: str
    lat: float
    lon: float
    distance_km: float
    heading_diff_deg: float
    operator: str


@dataclass(frozen=True)
class SearchResult:
    station: ChargingStation
    search_radius_km: float  # Radius-Stufe, in der die Station gefunden wurde


def parse_max_radius(raw: str) -> float:
    """Liest SEARCH_MAX_RADIUS_KM. Leer → Default 50 km, ungültig → ValueError."""
    if not raw.strip():
        return DEFAULT_MAX_RADIUS_KM
    error = ValueError(
        f"SEARCH_MAX_RADIUS_KM ungültig: '{raw}' — erwartet eine positive Zahl in km, z. B. 50"
    )
    try:
        value = float(raw)
    except ValueError:
        raise error from None
    if not math.isfinite(value) or value <= 0:
        raise error
    return value


def radius_steps(start_km: float, max_km: float) -> list[float]:
    """Verdoppelt den Start-Radius bis zum Maximum; das Maximum ist immer die letzte Stufe."""
    steps: list[float] = []
    radius = start_km
    while radius < max_km:
        steps.append(radius)
        radius *= 2
    steps.append(max_km)
    return steps


def _best_in_pool(pool: list[ChargingStation]) -> ChargingStation:
    in_corridor = [s for s in pool if s.heading_diff_deg <= HEADING_CORRIDOR_DEG]
    candidates = in_corridor if in_corridor else pool
    return min(candidates, key=lambda s: s.distance_km)


def select_in_steps(pool: list[ChargingStation], steps: list[float]) -> SearchResult | None:
    """
    Wählt die Station in der ersten Stufe, in der überhaupt etwas liegt.
    Innerhalb dieser Stufe gewinnt die nächste im Korridor, sonst die schlicht nächste.
    Leerer Pool oder alles jenseits der letzten Stufe → None.
    """
    for radius in steps:
        reachable = [s for s in pool if s.distance_km <= radius]
        if reachable:
            return SearchResult(_best_in_pool(reachable), radius)
    return None


def _bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def _angular_diff(a: float, b: float) -> float:
    diff = abs(a - b) % 360
    return min(diff, 360 - diff)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def _station_at(
    lat: float, lon: float, heading: float,
    slat: float, slon: float, name: str, address: str, operator: str,
) -> ChargingStation:
    return ChargingStation(
        name=name,
        address=address,
        lat=slat, lon=slon,
        distance_km=_haversine_km(lat, lon, slat, slon),
        heading_diff_deg=_angular_diff(heading, _bearing(lat, lon, slat, slon)),
        operator=operator,
    )


class StationSource(Protocol):
    """Eine Datenquelle für Ladestationen. Fehler fängt jede Quelle selbst ab → []."""

    def fetch(
        self, lat: float, lon: float, heading: float, network: str, radius_km: float
    ) -> list[ChargingStation]: ...


class GoingElectricSource:
    """GoingElectric: beste Abdeckung in DE/AT/CH, braucht GOINGELECTRIC_API_KEY."""

    def fetch(
        self, lat: float, lon: float, heading: float, network: str, radius_km: float
    ) -> list[ChargingStation]:
        ge_key = os.environ.get("GOINGELECTRIC_API_KEY", "")
        if not ge_key:
            return []

        # Keyword auf exakten GE-Namen mappen
        ge_network = GE_NETWORK_MAP.get(network.lower(), network)

        try:
            resp = requests.get(GE_API_URL, params={
                "key": ge_key,
                "lat": lat, "lng": lon,
                "radius": math.ceil(radius_km),  # GE erwartet ganzzahlige km
                "networks": ge_network,
                "orderby": "distance",
            }, timeout=10)
            resp.raise_for_status()
        except Exception:
            return []

        pool: list[ChargingStation] = []
        for loc in resp.json().get("chargelocations", []):
            coords = loc.get("coordinates", {})
            slat, slon = coords.get("lat"), coords.get("lng")
            if slat is None or slon is None:
                continue
            addr = loc.get("address", {})
            pool.append(_station_at(
                lat, lon, heading, slat, slon,
                name=loc.get("name", "Unbekannte Station"),
                address=f"{addr.get('street', '')}, {addr.get('city', '')}".strip(", "),
                operator=ge_network,
            ))
        return pool


class OpenChargeMapSource:
    """OpenChargeMap: weltweit, ohne Länderfilter. Bekannte Betreiber per ID, sonst Teilstring."""

    def fetch(
        self, lat: float, lon: float, heading: float, network: str, radius_km: float
    ) -> list[ChargingStation]:
        operator_ids = OCM_OPERATOR_IDS.get(network.lower())
        params: dict[str, object] = {
            "output": "json",
            "latitude": lat, "longitude": lon,
            "distance": radius_km, "distanceunit": "KM",
            "maxresults": 100,
            "compact": "false",
            "verbose": "false",
        }
        if operator_ids:
            params["operatorid"] = ",".join(str(i) for i in operator_ids)
        ocm_key = os.environ.get("OPENCHARGEMAP_API_KEY", "")
        if ocm_key:
            params["key"] = ocm_key

        try:
            resp = requests.get(OCM_API_URL, params=params, timeout=10)
            resp.raise_for_status()
        except Exception:
            return []

        pool: list[ChargingStation] = []
        for poi in resp.json():
            operator_title = (poi.get("OperatorInfo") or {}).get("Title", "")
            if not operator_ids and network.lower() not in operator_title.lower():
                continue
            addr = poi.get("AddressInfo", {})
            slat, slon = addr.get("Latitude"), addr.get("Longitude")
            if slat is None or slon is None:
                continue
            pool.append(_station_at(
                lat, lon, heading, slat, slon,
                name=addr.get("Title", "Unbekannte Station"),
                address=f"{addr.get('AddressLine1', '')}, {addr.get('Town', '')}".strip(", "),
                operator=operator_title,
            ))
        return pool


def _default_sources() -> list[StationSource]:
    # Reihenfolge = Vorrang bei Dubletten
    return [GoingElectricSource(), OpenChargeMapSource()]


def _is_duplicate(a: ChargingStation, b: ChargingStation) -> bool:
    return _haversine_km(a.lat, a.lon, b.lat, b.lon) * 1000 < DUPLICATE_DISTANCE_M


def _deduplicate(pools: list[list[ChargingStation]]) -> list[ChargingStation]:
    """Führt die Pools zusammen; bei Dubletten gewinnt der Eintrag des früheren Pools."""
    merged: list[ChargingStation] = []
    for pool in pools:
        merged.extend(s for s in pool if not any(_is_duplicate(s, kept) for kept in merged))
    return merged


def _safe_fetch(
    source: StationSource,
    lat: float, lon: float, heading: float, network: str, radius_km: float,
) -> list[ChargingStation]:
    # Letzte Sicherung: auch ein unerwarteter Fehler (z. B. kaputtes JSON) einer
    # Quelle darf die anderen nicht blockieren.
    try:
        return source.fetch(lat, lon, heading, network, radius_km)
    except Exception:
        return []


def merged_pool(
    lat: float, lon: float, heading: float, network: str, radius_km: float,
    sources: Sequence[StationSource],
    deadline_s: float = SOURCE_DEADLINE_S,
) -> list[ChargingStation]:
    """
    Fragt alle Quellen parallel (je genau einmal) und liefert den deduplizierten Pool.
    Quellen, die nach deadline_s noch nicht fertig sind, tragen nichts bei.
    """
    if not sources:
        return []
    executor = ThreadPoolExecutor(max_workers=len(sources))
    futures = [
        executor.submit(_safe_fetch, source, lat, lon, heading, network, radius_km)
        for source in sources
    ]
    done, _ = wait(futures, timeout=deadline_s)
    # Nicht auf hängende Threads warten (kein with-Block!): Sie laufen im
    # Hintergrund bis zu ihrem eigenen Request-Timeout aus, ihr Ergebnis wird verworfen.
    executor.shutdown(wait=False, cancel_futures=True)
    pools = [f.result() if f in done else [] for f in futures]  # Reihenfolge bleibt erhalten
    return _deduplicate(pools)


def find_nearest(
    lat: float,
    lon: float,
    heading: float,
    network: str,
    radius_km: float = 15.0,
    max_radius_km: float = DEFAULT_MAX_RADIUS_KM,
    sources: Sequence[StationSource] | None = None,
) -> SearchResult | None:
    """
    Findet die nächste Ladestation in Fahrtrichtung, beginnend bei radius_km
    und stufenweise erweitert bis max_radius_km.
    Fragt alle Quellen (Standard: GoingElectric und OpenChargeMap) parallel mit dem
    Maximal-Radius ab und wertet den zusammengeführten, deduplizierten Pool aus.
    """
    if sources is None:
        sources = _default_sources()
    pool = merged_pool(lat, lon, heading, network, max_radius_km, sources,
                       deadline_s=SOURCE_DEADLINE_S)
    return select_in_steps(pool, radius_steps(radius_km, max_radius_km))
