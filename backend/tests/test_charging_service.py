import threading
import time
from dataclasses import replace

import pytest

from services import charging_service
from services.charging_service import (
    ChargingStation,
    SearchResult,
    find_nearest,
    parse_max_radius,
    radius_steps,
    select_in_steps,
)

# Fahrzeug bei Frankfurt, Fahrtrichtung Nord. 1° Breite ≈ 111,2 km.
CAR_LAT, CAR_LON = 50.0, 8.0
KM_PER_DEG_LAT = 111.195


def station(name: str, distance_km: float, heading_diff_deg: float) -> ChargingStation:
    return ChargingStation(
        name=name, address="", lat=0.0, lon=0.0,
        distance_km=distance_km, heading_diff_deg=heading_diff_deg, operator="Test",
    )


# --- radius_steps -----------------------------------------------------------

@pytest.mark.parametrize("start, maximum, expected", [
    (10, 50, [10, 20, 40, 50]),
    (40, 50, [40, 50]),
    (25, 50, [25, 50]),
    (50, 50, [50]),
    (80, 50, [50]),
    (15, 50, [15, 30, 50]),
])
def test_radius_steps_verdoppelt_bis_zum_maximum(start, maximum, expected):
    assert radius_steps(start, maximum) == expected


# --- select_in_steps --------------------------------------------------------

STEPS = [10.0, 20.0, 40.0, 50.0]


def test_korridor_station_in_erster_stufe_gewinnt():
    pool = [station("hinten", 3, 170), station("vorn", 8, 10), station("vorn weit", 9, 5)]

    result = select_in_steps(pool, STEPS)

    assert result == SearchResult(station=pool[1], search_radius_km=10.0)


def test_nicht_korridor_in_stufe_eins_schlaegt_korridor_in_spaeterer_stufe():
    # Stadt: 2 km seitlich ist besser als 30 km voraus — der Start-Radius entscheidet.
    seitlich = station("seitlich", 2, 90)
    voraus = station("voraus", 30, 0)

    result = select_in_steps([seitlich, voraus], STEPS)

    assert result == SearchResult(station=seitlich, search_radius_km=10.0)


def test_autobahn_station_voraus_schlaegt_naehere_hinter_dem_auto():
    # Autobahn (Start 40): 8 km hinten darf nicht gegen 25 km voraus gewinnen.
    hinten = station("hinten", 8, 180)
    voraus = station("voraus", 25, 10)

    result = select_in_steps([hinten, voraus], [40.0, 50.0])

    assert result == SearchResult(station=voraus, search_radius_km=40.0)


def test_innerhalb_einer_stufe_hat_der_korridor_vorrang():
    korridor = station("korridor", 15, 30)
    seitlich = station("seitlich", 18, 90)

    result = select_in_steps([seitlich, korridor], STEPS)

    assert result == SearchResult(station=korridor, search_radius_km=20.0)


def test_ohne_korridor_gewinnt_die_naechste_in_beliebiger_richtung():
    pool = [station("seitlich", 30, 90), station("hinten", 15, 180)]

    result = select_in_steps(pool, STEPS)

    assert result == SearchResult(station=pool[1], search_radius_km=20.0)


def test_leerer_pool_ergibt_none():
    assert select_in_steps([], STEPS) is None


def test_station_genau_auf_der_stufengrenze_zaehlt_zur_stufe():
    grenze = station("grenze", 10.0, 0)

    result = select_in_steps([grenze], STEPS)

    assert result == SearchResult(station=grenze, search_radius_km=10.0)


def test_korridorgrenze_60_grad_zaehlt_zum_korridor():
    grenze = station("60 Grad", 15, 60)
    hinten = station("hinten", 12, 61)

    result = select_in_steps([grenze, hinten], STEPS)

    assert result == SearchResult(station=grenze, search_radius_km=20.0)


def test_station_jenseits_der_letzten_stufe_wird_ignoriert():
    assert select_in_steps([station("zu weit", 50.5, 0)], STEPS) is None


# --- parse_max_radius -------------------------------------------------------

@pytest.mark.parametrize("raw, expected", [("", 50.0), ("  ", 50.0), ("30", 30.0), ("37.5", 37.5)])
def test_parse_max_radius(raw, expected):
    assert parse_max_radius(raw) == expected


@pytest.mark.parametrize("raw", ["abc", "0", "-5", "nan", "inf"])
def test_parse_max_radius_lehnt_ungueltige_werte_ab(raw):
    with pytest.raises(ValueError, match="SEARCH_MAX_RADIUS_KM"):
        parse_max_radius(raw)


# --- find_nearest mit gemocktem requests.get --------------------------------

class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


class FakeGet:
    """Ersetzt requests.get: liefert je URL eine feste Antwort und protokolliert Aufrufe."""

    def __init__(self, ge_payload=None, ocm_payload=None, failing_urls=()):
        self.responses = {
            charging_service.GE_API_URL: ge_payload if ge_payload is not None else {"chargelocations": []},
            charging_service.OCM_API_URL: ocm_payload if ocm_payload is not None else [],
        }
        self.failing_urls = set(failing_urls)
        # list.append ist unter CPython atomar — reicht für die parallelen Quellen-Threads.
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        if url in self.failing_urls:
            raise charging_service.requests.ConnectionError(f"{url} nicht erreichbar")
        return FakeResponse(self.responses[url])

    def calls_to(self, url):
        return [params for called_url, params in self.calls if called_url == url]


def ge_location(name: str, km_north: float, km_east: float = 0.0) -> dict:
    return {
        "name": name,
        "address": {"street": "Teststr. 1", "city": "Teststadt"},
        "coordinates": {
            "lat": CAR_LAT + km_north / KM_PER_DEG_LAT,
            "lng": CAR_LON + km_east / (KM_PER_DEG_LAT * 0.6428),  # cos(50°)
        },
    }


def ocm_poi(name: str, km_north: float, operator: str = "Shell Recharge",
            km_east: float = 0.0) -> dict:
    return {
        "OperatorInfo": {"Title": operator},
        "AddressInfo": {
            "Title": name, "AddressLine1": "Teststr. 1", "Town": "Teststadt",
            "Latitude": CAR_LAT + km_north / KM_PER_DEG_LAT,
            "Longitude": CAR_LON + km_east / (KM_PER_DEG_LAT * 0.6428),  # cos(50°)
        },
    }


@pytest.fixture
def fake_get(monkeypatch):
    def install(**payloads):
        fake = FakeGet(**payloads)
        monkeypatch.setattr(charging_service.requests, "get", fake)
        return fake
    return install


@pytest.fixture
def ge_key(monkeypatch):
    monkeypatch.setenv("GOINGELECTRIC_API_KEY", "ge-test")


def test_beide_quellen_werden_genau_einmal_mit_maximalradius_gefragt(fake_get, ge_key):
    fake = fake_get(ge_payload={"chargelocations": [
        ge_location("hinten", -8), ge_location("voraus", 25),
    ]})

    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell",
                          radius_km=40, max_radius_km=50)

    ge_calls = fake.calls_to(charging_service.GE_API_URL)
    assert len(ge_calls) == 1
    assert ge_calls[0]["radius"] == 50
    ocm_calls = fake.calls_to(charging_service.OCM_API_URL)
    assert len(ocm_calls) == 1
    assert ocm_calls[0]["distance"] == 50
    assert result.station.name == "voraus"
    assert result.search_radius_km == 40


def test_goingelectric_radius_wird_aufgerundet(fake_get, ge_key):
    fake = fake_get(ge_payload={"chargelocations": [ge_location("voraus", 5)]})

    find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell", radius_km=10, max_radius_km=37.5)

    assert fake.calls_to(charging_service.GE_API_URL)[0]["radius"] == 38


def test_leerer_ge_pool_liefert_ocm_station_mit_lokalem_betreiberfilter(fake_get, ge_key):
    fake_get(ocm_payload=[
        ocm_poi("fremd", 2, operator="EnBW"),
        ocm_poi("maingau voraus", 18, operator="Maingau Energie"),
    ])

    # Maingau hat keine OCM-Betreiber-ID → lokaler Teilstring-Filter
    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="maingau",
                          radius_km=15, max_radius_km=50)

    assert result.station.name == "maingau voraus"
    assert result.search_radius_km == 30


def test_ohne_ge_key_wird_nur_ocm_gefragt(fake_get, monkeypatch):
    monkeypatch.delenv("GOINGELECTRIC_API_KEY", raising=False)
    fake = fake_get(ocm_payload=[ocm_poi("shell", 5)])

    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell", radius_km=15)

    assert fake.calls_to(charging_service.GE_API_URL) == []
    assert result.search_radius_km == 15


def test_nichts_gefunden_ergibt_none(fake_get, ge_key):
    fake_get()

    assert find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell", radius_km=15) is None


# --- Zusammenführung der Quellen ---------------------------------------------

def test_naehere_ocm_station_schlaegt_ge_station(fake_get, ge_key):
    fake_get(
        ge_payload={"chargelocations": [ge_location("ge weit", 9)]},
        ocm_payload=[ocm_poi("ocm nah", 3)],
    )

    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell", radius_km=10)

    assert result.station.name == "ocm nah"


def test_dublette_unter_150_m_erscheint_nur_einmal_und_ge_gewinnt(fake_get, ge_key):
    # OCM-Eintrag liegt 100 m näher am Auto, ist aber dieselbe Station → GE-Eintrag bleibt.
    fake_get(
        ge_payload={"chargelocations": [ge_location("GE-Name", 5.0)]},
        ocm_payload=[ocm_poi("OCM-Name", 4.9)],
    )

    pool = charging_service.merged_pool(
        CAR_LAT, CAR_LON, 0, "shell", 50,
        [charging_service.GoingElectricSource(), charging_service.OpenChargeMapSource()],
    )

    assert [s.name for s in pool] == ["GE-Name"]


def test_stationen_ueber_150_m_auseinander_bleiben_beide_erhalten(fake_get, ge_key):
    fake_get(
        ge_payload={"chargelocations": [ge_location("GE-Name", 5.0)]},
        ocm_payload=[ocm_poi("OCM-Name", 5.0, km_east=0.2)],
    )

    pool = charging_service.merged_pool(
        CAR_LAT, CAR_LON, 0, "shell", 50,
        [charging_service.GoingElectricSource(), charging_service.OpenChargeMapSource()],
    )

    assert sorted(s.name for s in pool) == ["GE-Name", "OCM-Name"]


def test_ocm_wird_ohne_laenderfilter_gefragt(fake_get, ge_key):
    fake = fake_get()

    find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell", radius_km=15)

    assert "countrycode" not in fake.calls_to(charging_service.OCM_API_URL)[0]


def test_ocm_ohne_bekannte_betreiber_id_fragt_ohne_operatorid(fake_get, ge_key):
    fake = fake_get()

    find_nearest(CAR_LAT, CAR_LON, heading=0, network="maingau", radius_km=15)

    assert "operatorid" not in fake.calls_to(charging_service.OCM_API_URL)[0]


def test_electra_fragt_ocm_per_betreiber_id_und_filtert_nicht_per_teilstring(fake_get, ge_key):
    # Mit operatorid filtert die API serverseitig — der Titel zählt lokal nicht mehr.
    fake = fake_get(ocm_payload=[ocm_poi("Electra Paris", 4, operator="Unbekannter Titel")])

    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="electra", radius_km=15)

    assert fake.calls_to(charging_service.OCM_API_URL)[0]["operatorid"] == "3489"
    assert result.station.name == "Electra Paris"


def test_electra_hat_genau_die_ocm_betreiber_id_3489():
    # Nicht „Electra (EG)“ 3883 oder „L'electra (ES)“ 3770 — die würden per Teilstring matchen.
    assert charging_service.OCM_OPERATOR_IDS["electra"] == (3489,)


@pytest.mark.parametrize("network, expected", [
    ("ionity",  (3299,)),
    ("enbw",    (86,)),
    ("aral",    (3455,)),
    ("fastned", (74,)),
    ("allego",  (103,)),
    ("lidl",    (38,)),
    ("mer",     (3492,)),
    ("aldi",    (3464,)),
    ("ewe",     (127, 125)),                         # „EWE“ und „SWB / EWE“
    ("tesla",   (3534,)),                            # nur für alle Autos offene Supercharger
    ("shell",   (156, 47, 157, 3709, 3392, 3508)),   # DE, NL, BE, FR, UK, ES
])
def test_ocm_betreiber_ids_der_netzwerke(network, expected):
    assert charging_service.OCM_OPERATOR_IDS[network] == expected


def test_tesla_only_supercharger_sind_ausgeschlossen():
    # OCM 23 = „Tesla (Tesla-only charging)“ — dort kann ein Kia nicht laden.
    assert 23 not in charging_service.OCM_OPERATOR_IDS["tesla"]


def test_maingau_hat_bewusst_keine_ocm_id():
    assert "maingau" not in charging_service.OCM_OPERATOR_IDS


def test_rewe_ist_entfernt():
    # Am 2026-12-07 geprüft: weder GoingElectric noch OCM liefern REWE-Stationen.
    assert "rewe" not in charging_service.GE_NETWORK_MAP
    assert "rewe" not in charging_service.OCM_OPERATOR_IDS


def test_mehrere_betreiber_ids_werden_komma_getrennt_gesendet(fake_get, ge_key):
    fake = fake_get()

    find_nearest(CAR_LAT, CAR_LON, heading=0, network="ewe", radius_km=15)

    assert fake.calls_to(charging_service.OCM_API_URL)[0]["operatorid"] == "127,125"


def test_electra_wird_auf_goingelectric_namen_gemappt(fake_get, ge_key):
    fake = fake_get()

    find_nearest(CAR_LAT, CAR_LON, heading=0, network="electra", radius_km=15)

    assert fake.calls_to(charging_service.GE_API_URL)[0]["networks"] == "Electra"


def test_kaputte_ge_quelle_blockiert_ocm_nicht(fake_get, ge_key):
    fake_get(ocm_payload=[ocm_poi("shell ocm", 5)],
             failing_urls=[charging_service.GE_API_URL])

    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell", radius_km=15)

    assert result.station.name == "shell ocm"


def test_kaputte_ocm_quelle_blockiert_ge_nicht(fake_get, ge_key):
    fake_get(ge_payload={"chargelocations": [ge_location("shell ge", 5)]},
             failing_urls=[charging_service.OCM_API_URL])

    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell", radius_km=15)

    assert result.station.name == "shell ge"


class ExplodingSource:
    def fetch(self, lat, lon, heading, network, radius_km):
        raise RuntimeError("Quelle kaputt")


class FixedSource:
    def __init__(self, stations):
        self.stations = stations
        self.calls = []

    def fetch(self, lat, lon, heading, network, radius_km):
        self.calls.append(radius_km)
        return self.stations


def test_quellen_sind_injizierbar_und_werfende_quelle_wird_ignoriert():
    fixed = FixedSource([station("injiziert", 5, 0)])

    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell",
                          radius_km=10, max_radius_km=50,
                          sources=[ExplodingSource(), fixed])

    assert fixed.calls == [50]
    assert result.station.name == "injiziert"


# --- Zeitlimit für Quellen ---------------------------------------------------

class BlockingSource:
    """Hängt, bis der Test sie freigibt — simuliert z. B. einen DNS-Hänger."""

    def __init__(self, stations):
        self.stations = stations
        self.release = threading.Event()

    def fetch(self, lat, lon, heading, network, radius_km):
        self.release.wait(timeout=5)
        return self.stations


@pytest.fixture
def blocking_source():
    source = BlockingSource([station("zu spät", 1, 0)])
    yield source
    source.release.set()  # hängenden Thread nach dem Test freigeben


def test_haengende_quelle_bremst_die_suche_nicht_ueber_das_zeitlimit(blocking_source):
    fast = FixedSource([station("schnell", 5, 0)])

    start = time.perf_counter()
    pool = charging_service.merged_pool(
        CAR_LAT, CAR_LON, 0, "shell", 50, [blocking_source, fast], deadline_s=0.2,
    )
    elapsed = time.perf_counter() - start

    assert elapsed < 1.0
    assert [s.name for s in pool] == ["schnell"]


def test_alle_quellen_zu_langsam_ergibt_leeren_pool(blocking_source):
    pool = charging_service.merged_pool(
        CAR_LAT, CAR_LON, 0, "shell", 50, [blocking_source], deadline_s=0.1,
    )

    assert pool == []


def test_rechtzeitige_quellen_werden_alle_genutzt():
    a = FixedSource([station("a", 5, 0)])
    # station() setzt lat/lon auf 0,0 — ohne eigene Koordinaten wäre „b“ eine Dublette von „a“.
    b = FixedSource([replace(station("b", 7, 0), lat=1.0)])

    pool = charging_service.merged_pool(CAR_LAT, CAR_LON, 0, "shell", 50, [a, b], deadline_s=1.0)

    assert {s.name for s in pool} == {"a", "b"}


def test_standard_zeitlimit_ist_zwei_sekunden():
    assert charging_service.SOURCE_DEADLINE_S == 2.0


def test_find_nearest_nutzt_das_zeitlimit(blocking_source, monkeypatch):
    monkeypatch.setattr(charging_service, "SOURCE_DEADLINE_S", 0.2)
    fast = FixedSource([station("schnell", 5, 0)])

    start = time.perf_counter()
    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell",
                          radius_km=10, max_radius_km=50, sources=[blocking_source, fast])

    assert time.perf_counter() - start < 1.0
    assert result.station.name == "schnell"
