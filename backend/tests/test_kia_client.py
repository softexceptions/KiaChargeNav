from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from services.kia_client import (
    KiaClient,
    KiaCredentialsMissingError,
    OdometerReading,
    OdometerUnavailableError,
)

CET = timezone(timedelta(hours=1))
UPDATED = datetime(2026, 11, 3, 21, 35, 38, tzinfo=CET)


class FakeVehicleManager:
    """Testdouble — ersetzt den echten VehicleManager, kein Netzwerkzugriff."""

    def __init__(self, odometer=41575.5, last_updated_at=UPDATED, fail_on=None):
        self.vehicle = SimpleNamespace(odometer=odometer, last_updated_at=last_updated_at)
        self.fail_on = fail_on
        self.sent = []
        self.updated = []

    def _maybe_fail(self, name):
        if self.fail_on == name:
            raise RuntimeError(f"{name} fehlgeschlagen")

    def check_and_refresh_token(self):
        self._maybe_fail("token")

    def set_navigation(self, vehicle_id, poi_list):
        self._maybe_fail("navigation")
        self.sent.append((vehicle_id, poi_list))
        return "msg-123"

    def update_vehicle_with_cached_state(self, vehicle_id):
        self._maybe_fail("update")
        self.updated.append(vehicle_id)

    def get_vehicle(self, vehicle_id):
        return self.vehicle


class FakeFactory:
    def __init__(self, *managers):
        self.managers = list(managers)
        self.calls = []

    def __call__(self, username, password, pin):
        self.calls.append((username, password, pin))
        return self.managers[len(self.calls) - 1]


def make_client(factory, **overrides):
    params = dict(username="u@test.de", password="pw", pin="1234", vehicle_id="veh-1")
    params.update(overrides)
    return KiaClient(**params, vm_factory=factory)


def test_send_destination_liefert_message_id():
    vm = FakeVehicleManager()
    client = make_client(FakeFactory(vm))

    msg_id = client.send_destination("Shell Recharge", "Hauptstr. 1, Berlin", 52.5, 13.4)

    assert msg_id == "msg-123"
    vehicle_id, pois = vm.sent[0]
    assert vehicle_id == "veh-1"
    assert pois[0].name == "Shell Recharge"
    assert pois[0].addr == "Hauptstr. 1, Berlin"
    assert (pois[0].coord.lat, pois[0].coord.lon) == (52.5, 13.4)


def test_vehicle_manager_wird_mit_zugangsdaten_erzeugt_und_wiederverwendet():
    factory = FakeFactory(FakeVehicleManager())
    client = make_client(factory)

    client.get_odometer()
    client.get_odometer()

    assert factory.calls == [("u@test.de", "pw", "1234")]


def test_get_odometer_liefert_stand_und_zeitpunkt():
    vm = FakeVehicleManager()
    client = make_client(FakeFactory(vm))

    assert client.get_odometer() == OdometerReading(km=41575.5, measured_at=UPDATED)
    assert vm.updated == ["veh-1"]


def test_get_odometer_ohne_zeitstempel_nimmt_aktuelle_zeit():
    client = make_client(FakeFactory(FakeVehicleManager(last_updated_at=None)))
    before = datetime.now(timezone.utc)

    reading = client.get_odometer()

    assert reading.measured_at.tzinfo is not None
    assert before <= reading.measured_at <= datetime.now(timezone.utc)


def test_get_odometer_ohne_kilometerstand_wirft_eigene_exception():
    client = make_client(FakeFactory(FakeVehicleManager(odometer=None)))

    with pytest.raises(OdometerUnavailableError):
        client.get_odometer()


@pytest.mark.parametrize("fail_on", ["token", "update"])
def test_fehler_bei_get_odometer_verwirft_vehicle_manager(fail_on):
    factory = FakeFactory(FakeVehicleManager(fail_on=fail_on), FakeVehicleManager())
    client = make_client(factory)

    with pytest.raises(RuntimeError):
        client.get_odometer()
    client.get_odometer()  # baut einen neuen VehicleManager

    assert len(factory.calls) == 2


def test_fehler_bei_send_destination_verwirft_vehicle_manager():
    factory = FakeFactory(FakeVehicleManager(fail_on="navigation"), FakeVehicleManager())
    client = make_client(factory)

    with pytest.raises(RuntimeError, match="navigation fehlgeschlagen"):
        client.send_destination("A", "B", 1.0, 2.0)
    assert client.send_destination("A", "B", 1.0, 2.0) == "msg-123"

    assert len(factory.calls) == 2


def test_fehler_der_factory_wird_weitergereicht_und_beim_naechsten_mal_neu_versucht():
    calls = []

    def factory(username, password, pin):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("Login fehlgeschlagen")
        return FakeVehicleManager()

    client = make_client(factory)

    with pytest.raises(RuntimeError, match="Login"):
        client.get_odometer()
    assert client.get_odometer().km == 41575.5


@pytest.mark.parametrize("missing", ["username", "password", "pin", "vehicle_id"])
def test_fehlende_zugangsdaten_ohne_login_versuch(missing):
    factory = FakeFactory(FakeVehicleManager())
    client = make_client(factory, **{missing: ""})

    with pytest.raises(KiaCredentialsMissingError):
        client.get_odometer()
    assert factory.calls == []
