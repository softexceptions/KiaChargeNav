from datetime import date, datetime, timedelta, timezone

import pytest

from services.kia_client import OdometerReading
from services.mileage_service import MileageService, parse_baseline
from services.odometer_store import OdometerStore, Snapshot

CET = timezone(timedelta(hours=1))
MEASURED = datetime(2026, 11, 3, 21, 35, 38, tzinfo=CET)
SEED = Snapshot(date(2025, 12, 26), 26541.0)


class FakeSource:
    def __init__(self, *readings: OdometerReading):
        self.readings = list(readings)
        self.calls = 0

    def get_odometer(self) -> OdometerReading:
        self.calls += 1
        return self.readings[min(self.calls, len(self.readings)) - 1]


class FakeClock:
    def __init__(self, now: datetime):
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def store(tmp_path):
    return OdometerStore(tmp_path / "odometer.json")


def make_service(source, store, seed=None, clock=None, ttl=timedelta(minutes=15)):
    return MileageService(
        source=source,
        store=store,
        seed=seed,
        clock=clock or FakeClock(MEASURED),
        cache_ttl=ttl,
    )


# --- Berechnung -------------------------------------------------------------

def test_km_seit_seed_aus_dem_vorjahr(store):
    service = make_service(FakeSource(OdometerReading(41575.5, MEASURED)), store, seed=SEED)

    result = service.get_mileage()

    assert result.km == 15034.5
    assert result.since == date(2025, 12, 26)
    assert result.odometer_km == 41575.5
    assert result.measured_at == MEASURED


def test_messung_wird_im_store_abgelegt(store):
    make_service(FakeSource(OdometerReading(41575.5, MEASURED)), store, seed=SEED).get_mileage()

    assert store.all() == [Snapshot(date(2026, 11, 3), 41575.5)]


def test_seed_wird_nicht_in_die_datei_geschrieben(store):
    make_service(FakeSource(OdometerReading(41575.5, MEASURED)), store, seed=SEED).get_mileage()

    assert SEED not in store.all()


def test_snapshot_vom_neujahrstag_ist_startwert(store):
    store.add(Snapshot(date(2027, 1, 1), 45000.0))
    measured = datetime(2027, 3, 1, 12, 0, tzinfo=CET)
    service = make_service(FakeSource(OdometerReading(46000.0, measured)), store, seed=SEED)

    result = service.get_mileage()

    assert result.since == date(2027, 1, 1)
    assert result.km == 1000.0


def test_juengster_snapshot_vor_jahresbeginn_ist_startwert(store):
    store.add(Snapshot(date(2026, 12, 31), 44900.0))
    measured = datetime(2027, 3, 1, 12, 0, tzinfo=CET)
    service = make_service(FakeSource(OdometerReading(46000.0, measured)), store, seed=SEED)

    result = service.get_mileage()

    assert result.since == date(2026, 12, 31)
    assert result.km == 1100.0


def test_ohne_snapshot_vor_jahresbeginn_zaehlt_aeltester_im_jahr(store):
    store.add(Snapshot(date(2027, 2, 10), 45500.0))
    store.add(Snapshot(date(2027, 2, 20), 45800.0))
    measured = datetime(2027, 3, 1, 12, 0, tzinfo=CET)
    service = make_service(FakeSource(OdometerReading(46000.0, measured)), store)

    result = service.get_mileage()

    assert result.since == date(2027, 2, 10)
    assert result.km == 500.0


def test_erste_messung_ueberhaupt_ergibt_null_km(store):
    service = make_service(FakeSource(OdometerReading(41575.5, MEASURED)), store)

    result = service.get_mileage()

    assert result.km == 0.0
    assert result.since == date(2026, 11, 3)


def test_km_werden_nie_negativ(store):
    seed = Snapshot(date(2025, 12, 26), 50000.0)
    service = make_service(FakeSource(OdometerReading(41575.5, MEASURED)), store, seed=seed)

    assert service.get_mileage().km == 0.0


def test_km_werden_auf_eine_nachkommastelle_gerundet(store):
    service = make_service(FakeSource(OdometerReading(41575.56, MEASURED)), store, seed=SEED)

    assert service.get_mileage().km == 15034.6


# --- Cache ------------------------------------------------------------------

def test_innerhalb_der_ttl_wird_kia_nicht_erneut_abgefragt(store):
    source = FakeSource(OdometerReading(41575.5, MEASURED), OdometerReading(41600.0, MEASURED))
    clock = FakeClock(MEASURED)
    service = make_service(source, store, seed=SEED, clock=clock)

    service.get_mileage()
    clock.now += timedelta(minutes=14)
    result = service.get_mileage()

    assert source.calls == 1
    assert result.odometer_km == 41575.5


def test_nach_ablauf_der_ttl_wird_neu_abgefragt(store):
    source = FakeSource(OdometerReading(41575.5, MEASURED), OdometerReading(41600.0, MEASURED))
    clock = FakeClock(MEASURED)
    service = make_service(source, store, seed=SEED, clock=clock)

    service.get_mileage()
    clock.now += timedelta(minutes=15)
    result = service.get_mileage()

    assert source.calls == 2
    assert result.odometer_km == 41600.0


def test_fehler_der_quelle_wird_nicht_gecacht(store):
    class FailingOnceSource:
        calls = 0

        def get_odometer(self):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("Kia down")
            return OdometerReading(41575.5, MEASURED)

    source = FailingOnceSource()
    service = make_service(source, store, seed=SEED)

    with pytest.raises(RuntimeError):
        service.get_mileage()
    assert service.get_mileage().km == 15034.5


# --- Seed-Parsing -----------------------------------------------------------

def test_parse_baseline_gueltig():
    assert parse_baseline("2025-12-26:26541") == SEED


def test_parse_baseline_leer_ergibt_none():
    assert parse_baseline("") is None
    assert parse_baseline("   ") is None


@pytest.mark.parametrize("raw", ["26541", "2025-12-26", "2025-13-01:100", "2025-12-26:abc", "2025-12-26:-5"])
def test_parse_baseline_ungueltig(raw):
    with pytest.raises(ValueError, match="ODOMETER_BASELINE"):
        parse_baseline(raw)
