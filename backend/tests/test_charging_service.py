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

    def __init__(self, ge_payload=None, ocm_payload=None):
        self.responses = {
            charging_service.GE_API_URL: ge_payload if ge_payload is not None else {"chargelocations": []},
            charging_service.OCM_API_URL: ocm_payload if ocm_payload is not None else [],
        }
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url, params=None, timeout=None):
        self.calls.append((url, params))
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


def ocm_poi(name: str, km_north: float, operator: str = "Shell Recharge") -> dict:
    return {
        "OperatorInfo": {"Title": operator},
        "AddressInfo": {
            "Title": name, "AddressLine1": "Teststr. 1", "Town": "Teststadt",
            "Latitude": CAR_LAT + km_north / KM_PER_DEG_LAT, "Longitude": CAR_LON,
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


def test_goingelectric_wird_genau_einmal_mit_maximalradius_gefragt(fake_get, ge_key):
    fake = fake_get(ge_payload={"chargelocations": [
        ge_location("hinten", -8), ge_location("voraus", 25),
    ]})

    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell",
                          radius_km=40, max_radius_km=50)

    ge_calls = fake.calls_to(charging_service.GE_API_URL)
    assert len(ge_calls) == 1
    assert ge_calls[0]["radius"] == 50
    assert fake.calls_to(charging_service.OCM_API_URL) == []
    assert result.station.name == "voraus"
    assert result.search_radius_km == 40


def test_goingelectric_radius_wird_aufgerundet(fake_get, ge_key):
    fake = fake_get(ge_payload={"chargelocations": [ge_location("voraus", 5)]})

    find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell", radius_km=10, max_radius_km=37.5)

    assert fake.calls_to(charging_service.GE_API_URL)[0]["radius"] == 38


def test_leerer_ge_pool_faellt_auf_ocm_mit_maximalradius_zurueck(fake_get, ge_key):
    fake = fake_get(ocm_payload=[
        ocm_poi("fremd", 2, operator="EnBW"),
        ocm_poi("shell voraus", 18),
    ])

    result = find_nearest(CAR_LAT, CAR_LON, heading=0, network="shell",
                          radius_km=15, max_radius_km=50)

    assert len(fake.calls_to(charging_service.GE_API_URL)) == 1
    ocm_calls = fake.calls_to(charging_service.OCM_API_URL)
    assert len(ocm_calls) == 1
    assert ocm_calls[0]["distance"] == 50
    assert result.station.name == "shell voraus"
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
