from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import main
from main import app, get_kia_client, get_max_radius_km, get_mileage_service
from services.charging_service import ChargingStation, SearchResult
from services.mileage_service import MileageResult

CET = timezone(timedelta(hours=1))
HEADERS = {"X-Api-Key": "test-key"}


class FakeMileageService:
    def __init__(self, error: Exception | None = None):
        self.error = error

    def get_mileage(self) -> MileageResult:
        if self.error:
            raise self.error
        return MileageResult(
            km=15034.5,
            since=date(2025, 12, 26),
            odometer_km=41575.5,
            measured_at=datetime(2026, 11, 3, 21, 35, 38, tzinfo=CET),
        )


class FakeKiaClient:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.sent = []

    def send_destination(self, name, address, lat, lon):
        if self.error:
            raise self.error
        self.sent.append((name, address, lat, lon))
        return "msg-123"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("API_KEY", "test-key")
    monkeypatch.setenv("DRY_RUN", "false")
    yield TestClient(app)
    app.dependency_overrides = {}


def use(dependency, fake):
    app.dependency_overrides[dependency] = lambda: fake
    return fake


# --- /stats/mileage ---------------------------------------------------------

def test_mileage_liefert_vertrag(client):
    use(get_mileage_service, FakeMileageService())

    response = client.get("/stats/mileage", headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == {
        "km": 15034.5,
        "since": "2025-12-26",
        "odometer_km": 41575.5,
        "measured_at": "2026-11-03T21:35:38+01:00",
    }


def test_mileage_falscher_key_ergibt_401(client):
    use(get_mileage_service, FakeMileageService())

    response = client.get("/stats/mileage", headers={"X-Api-Key": "falsch"})

    assert response.status_code == 401


def test_mileage_kia_fehler_ergibt_502(client):
    use(get_mileage_service, FakeMileageService(error=RuntimeError("Timeout")))

    response = client.get("/stats/mileage", headers=HEADERS)

    assert response.status_code == 502
    assert response.json()["detail"] == "Fahrzeug nicht erreichbar: Timeout"


# --- /send ------------------------------------------------------------------

SEND_BODY = {"name": "Shell", "address": "Hauptstr. 1", "lat": 52.5, "lon": 13.4}


def test_send_falscher_key_ergibt_401(client):
    kia = use(get_kia_client, FakeKiaClient())

    response = client.post("/send", json=SEND_BODY, headers={"X-Api-Key": "falsch"})

    assert response.status_code == 401
    assert kia.sent == []


def test_send_nutzt_kia_client(client):
    kia = use(get_kia_client, FakeKiaClient())

    response = client.post("/send", json=SEND_BODY, headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == {"status": "sent", "message_id": "msg-123"}
    assert kia.sent == [("Shell", "Hauptstr. 1", 52.5, 13.4)]


def test_send_kia_fehler_ergibt_502(client):
    use(get_kia_client, FakeKiaClient(error=RuntimeError("Kia down")))

    response = client.post("/send", json=SEND_BODY, headers=HEADERS)

    assert response.status_code == 502
    assert response.json()["detail"] == "Kia down"


def test_send_dry_run_ruft_kia_nicht_auf(client, monkeypatch):
    monkeypatch.setenv("DRY_RUN", "true")
    kia = use(get_kia_client, FakeKiaClient())

    response = client.post("/send", json=SEND_BODY, headers=HEADERS)

    assert response.json() == {"status": "sent", "message_id": "dry-run"}
    assert kia.sent == []


# --- /find ------------------------------------------------------------------

def test_find_falscher_key_ergibt_401(client):
    body = {"lat": 52.5, "lon": 13.4, "heading": 90, "network": "shell"}

    response = client.post("/find", json=body, headers={"X-Api-Key": "falsch"})

    assert response.status_code == 401


FIND_BODY = {"lat": 52.5, "lon": 13.4, "heading": 90, "network": "shell", "radius_km": 10}


class FakeFinder:
    def __init__(self, result: SearchResult | None = None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.kwargs: dict = {}

    def __call__(self, **kwargs) -> SearchResult | None:
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return self.result


def use_finder(monkeypatch, finder: FakeFinder) -> FakeFinder:
    monkeypatch.setattr(main, "find_nearest", finder)
    return finder


def test_find_liefert_vertrag_mit_suchradius(client, monkeypatch):
    station = ChargingStation(
        name="Shell Recharge", address="Hauptstr. 1, Berlin", lat=52.51, lon=13.6,
        distance_km=23.456, heading_diff_deg=12.34, operator="Shell Recharge",
    )
    finder = use_finder(monkeypatch, FakeFinder(SearchResult(station, search_radius_km=40.0)))
    use(get_max_radius_km, 50.0)

    response = client.post("/find", json=FIND_BODY, headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == {
        "name": "Shell Recharge",
        "address": "Hauptstr. 1, Berlin",
        "lat": 52.51,
        "lon": 13.6,
        "distance_km": 23.5,
        "heading_diff_deg": 12.3,
        "operator": "Shell Recharge",
        "search_radius_km": 40.0,
    }
    assert finder.kwargs["radius_km"] == 10
    assert finder.kwargs["max_radius_km"] == 50.0


@pytest.mark.parametrize("max_km, text", [(50.0, "50"), (37.5, "37.5")])
def test_find_404_nennt_maximalradius(client, monkeypatch, max_km, text):
    use_finder(monkeypatch, FakeFinder(None))
    use(get_max_radius_km, max_km)

    response = client.post("/find", json=FIND_BODY, headers=HEADERS)

    assert response.status_code == 404
    assert response.json()["detail"] == f"Keine shell-Station im Umkreis von {text} km gefunden."


def test_find_api_fehler_ergibt_503(client, monkeypatch):
    use_finder(monkeypatch, FakeFinder(error=RuntimeError("Timeout")))

    response = client.post("/find", json=FIND_BODY, headers=HEADERS)

    assert response.status_code == 503


@pytest.mark.parametrize("radius", [0, -5])
def test_find_radius_ohne_positiven_wert_ergibt_422(client, monkeypatch, radius):
    finder = use_finder(monkeypatch, FakeFinder(None))

    response = client.post("/find", json={**FIND_BODY, "radius_km": radius}, headers=HEADERS)

    assert response.status_code == 422
    assert finder.kwargs == {}


# --- Start / Verdrahtung ----------------------------------------------------

@pytest.fixture
def fresh_singletons():
    get_kia_client.cache_clear()
    get_mileage_service.cache_clear()
    get_max_radius_km.cache_clear()
    yield
    get_kia_client.cache_clear()
    get_mileage_service.cache_clear()
    get_max_radius_km.cache_clear()


def test_ungueltiger_seed_bricht_den_start_ab(monkeypatch, fresh_singletons):
    monkeypatch.setenv("ODOMETER_BASELINE", "26541")

    with pytest.raises(ValueError, match="ODOMETER_BASELINE"):
        with TestClient(app):
            pass


def test_ungueltiger_maximalradius_bricht_den_start_ab(monkeypatch, tmp_path, fresh_singletons):
    monkeypatch.setenv("ODOMETER_BASELINE", "")
    monkeypatch.setenv("ODOMETER_STORE_PATH", str(tmp_path / "odometer.json"))
    monkeypatch.setenv("SEARCH_MAX_RADIUS_KM", "fünfzig")

    with pytest.raises(ValueError, match="SEARCH_MAX_RADIUS_KM"):
        with TestClient(app):
            pass


def test_start_ohne_kia_zugangsdaten_ohne_netzwerk(monkeypatch, tmp_path, fresh_singletons):
    for name in ("KIA_USERNAME", "KIA_PASSWORD", "KIA_PIN", "KIA_VEHICLE_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ODOMETER_BASELINE", "2025-12-26:26541")
    monkeypatch.setenv("ODOMETER_STORE_PATH", str(tmp_path / "odometer.json"))

    with TestClient(app) as client:
        response = client.get("/stats/mileage", headers=HEADERS)

    # Ohne Zugangsdaten kein Login-Versuch, sondern sauberer 502
    assert response.status_code == 502
    assert "Kia-Zugangsdaten fehlen" in response.json()["detail"]
