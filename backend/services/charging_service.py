"""
Ladestation-Suche via GoingElectric API (primär) mit OCM als Fallback.

Kernfunktion: find_nearest(lat, lon, heading, network, radius_km, max_radius_km)
→ findet die nächste Ladestation, die in Fahrtrichtung liegt.

Radius-Stufen:
  radius_km ist nur der Start-Radius. Die Stufen verdoppeln sich bis zum
  Maximal-Radius (z. B. 10 → 20 → 40 → 50). Jede Datenquelle wird nur EINMAL
  mit dem Maximal-Radius abgefragt, die Stufen werden lokal auf dem Pool ausgewertet.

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
import requests
from dataclasses import dataclass

GE_API_URL  = "https://api.goingelectric.de/chargepoints/"
OCM_API_URL = "https://api.openchargemap.io/v3/poi/"

HEADING_CORRIDOR_DEG = 60
DEFAULT_MAX_RADIUS_KM = 50.0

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
    "rewe":     "REWE",
    "maingau":  "Maingau Energie",
    "mer":      "Mer",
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


def _pool_via_goingelectric(
    lat: float, lon: float, heading: float, network: str, radius_km: float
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
    locations = resp.json().get("chargelocations", [])

    pool: list[ChargingStation] = []
    for loc in locations:
        coords = loc.get("coordinates", {})
        slat = coords.get("lat")
        slon = coords.get("lng")
        if slat is None or slon is None:
            continue
        addr = loc.get("address", {})
        address_str = f"{addr.get('street', '')}, {addr.get('city', '')}".strip(", ")
        dist = _haversine_km(lat, lon, slat, slon)
        bearing = _bearing(lat, lon, slat, slon)
        pool.append(ChargingStation(
            name=loc.get("name", "Unbekannte Station"),
            address=address_str,
            lat=slat, lon=slon,
            distance_km=dist,
            heading_diff_deg=_angular_diff(heading, bearing),
            operator=ge_network,
        ))

    return pool


def _pool_via_ocm(
    lat: float, lon: float, heading: float, network: str, radius_km: float
) -> list[ChargingStation]:
    ocm_key = os.environ.get("OPENCHARGEMAP_API_KEY", "")
    params = {
        "output": "json",
        "latitude": lat, "longitude": lon,
        "distance": radius_km, "distanceunit": "KM",
        "maxresults": 100,
        "countrycode": "DE",
        "compact": "false",
        "verbose": "false",
    }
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
        if network.lower() not in operator_title.lower():
            continue
        addr = poi.get("AddressInfo", {})
        slat, slon = addr.get("Latitude"), addr.get("Longitude")
        if slat is None or slon is None:
            continue
        dist = _haversine_km(lat, lon, slat, slon)
        bearing = _bearing(lat, lon, slat, slon)
        pool.append(ChargingStation(
            name=addr.get("Title", "Unbekannte Station"),
            address=f"{addr.get('AddressLine1', '')}, {addr.get('Town', '')}".strip(", "),
            lat=slat, lon=slon,
            distance_km=dist,
            heading_diff_deg=_angular_diff(heading, bearing),
            operator=operator_title,
        ))

    return pool


def find_nearest(
    lat: float,
    lon: float,
    heading: float,
    network: str,
    radius_km: float = 15.0,
    max_radius_km: float = DEFAULT_MAX_RADIUS_KM,
) -> SearchResult | None:
    """
    Findet die nächste Ladestation in Fahrtrichtung, beginnend bei radius_km
    und stufenweise erweitert bis max_radius_km.
    Nutzt GoingElectric (primär, bessere DE-Abdeckung) mit OCM als Fallback.
    """
    pool = _pool_via_goingelectric(lat, lon, heading, network, max_radius_km)
    if not pool:
        pool = _pool_via_ocm(lat, lon, heading, network, max_radius_km)
    return select_in_steps(pool, radius_steps(radius_km, max_radius_km))
