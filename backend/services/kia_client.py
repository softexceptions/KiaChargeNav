"""
Schlanke Kapsel um den VehicleManager aus hyundai_kia_connect_api.

Der VehicleManager wird erst beim ersten Aufruf erzeugt (Login bei Kia) und
danach wiederverwendet. Wirft die Library eine Exception, wird er verworfen,
damit der nächste Aufruf mit einem frischen Login startet.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Callable, TypeVar

from hyundai_kia_connect_api import POICoord, POIInfo, Vehicle, VehicleManager

REGION_EUROPE = 1
BRAND_KIA = 1


class KiaCredentialsMissingError(RuntimeError):
    """Kia-Zugangsdaten oder Fahrzeug-ID fehlen in der Umgebung."""


class OdometerUnavailableError(RuntimeError):
    """Das Fahrzeug hat keinen Kilometerstand geliefert."""


@dataclass(frozen=True)
class OdometerReading:
    km: float
    measured_at: datetime


T = TypeVar("T")

VehicleManagerFactory = Callable[[str, str, str], VehicleManager]


def create_vehicle_manager(username: str, password: str, pin: str) -> VehicleManager:
    """Echte Factory: erzeugt den VehicleManager und loggt sich bei Kia ein."""
    vm = VehicleManager(
        region=REGION_EUROPE,
        brand=BRAND_KIA,
        username=username,
        password=password,
        pin=pin,
        language="de",
    )
    vm.check_and_refresh_token()
    return vm


class KiaClient:
    def __init__(
        self,
        username: str,
        password: str,
        pin: str,
        vehicle_id: str,
        vm_factory: VehicleManagerFactory = create_vehicle_manager,
    ):
        self._username = username
        self._password = password
        self._pin = pin
        self._vehicle_id = vehicle_id
        self._vm_factory = vm_factory
        self._vm: VehicleManager | None = None

    def send_destination(self, name: str, address: str, lat: float, lon: float) -> str:
        """Schickt ein Ziel per Send2Car ans Fahrzeug und liefert die Message-ID."""
        poi = POIInfo(name=name, addr=address, coord=POICoord(lat=lat, lon=lon))
        return self._call(lambda vm: vm.set_navigation(self._vehicle_id, [poi]))

    def get_odometer(self) -> OdometerReading:
        """Liest den zuletzt von Kia gecachten Kilometerstand (kein Wecken des Autos)."""

        def read(vm: VehicleManager) -> Vehicle:
            vm.update_vehicle_with_cached_state(self._vehicle_id)
            return vm.get_vehicle(self._vehicle_id)

        vehicle = self._call(read)
        if vehicle.odometer is None:
            raise OdometerUnavailableError("Fahrzeug liefert keinen Kilometerstand")
        measured_at = vehicle.last_updated_at or datetime.now().astimezone()
        return OdometerReading(km=float(vehicle.odometer), measured_at=measured_at)

    def _call(self, action: Callable[[VehicleManager], T]) -> T:
        """Führt eine Library-Aktion aus; bei jedem Fehler wird der VehicleManager verworfen."""
        try:
            vm = self._get_vm()
            vm.check_and_refresh_token()
            return action(vm)
        except Exception:
            self._vm = None  # nächster Aufruf baut neu auf (frischer Login)
            raise

    def _get_vm(self) -> VehicleManager:
        if self._vm is None:
            if not all((self._username, self._password, self._pin, self._vehicle_id)):
                raise KiaCredentialsMissingError(
                    "Kia-Zugangsdaten fehlen (KIA_USERNAME, KIA_PASSWORD, KIA_PIN, KIA_VEHICLE_ID)"
                )
            self._vm = self._vm_factory(self._username, self._password, self._pin)
        return self._vm
