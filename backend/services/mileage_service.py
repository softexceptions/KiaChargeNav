"""
Gefahrene Kilometer seit Jahresbeginn.

Kia hält Fahrtstatistiken nur ca. 3 Monate vor. Deshalb wird gerechnet:
aktueller Kilometerstand minus Startwert-Snapshot.

Startwert für Jahr Y:
  1. der jüngste Snapshot mit Datum ≤ 01.01.Y, sonst
  2. der älteste Snapshot in Jahr Y (ggf. die gerade gespeicherte Messung → 0 km).
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable, Protocol

from services.kia_client import OdometerReading
from services.odometer_store import Snapshot

DEFAULT_CACHE_TTL = timedelta(minutes=15)


class OdometerSource(Protocol):
    def get_odometer(self) -> OdometerReading: ...


class SnapshotStore(Protocol):
    def all(self) -> list[Snapshot]: ...

    def add(self, snapshot: Snapshot) -> None: ...


@dataclass(frozen=True)
class MileageResult:
    km: float
    since: date
    odometer_km: float
    measured_at: datetime


def parse_baseline(raw: str) -> Snapshot | None:
    """Liest ODOMETER_BASELINE im Format YYYY-MM-DD:KM. Leer → kein Seed."""
    if not raw.strip():
        return None
    try:
        day_str, km_str = raw.strip().split(":")
        snapshot = Snapshot(date.fromisoformat(day_str), float(km_str))
    except ValueError:
        raise ValueError(
            f"ODOMETER_BASELINE ungültig: '{raw}' — erwartet YYYY-MM-DD:KM, z. B. 2025-12-26:26541"
        ) from None
    if snapshot.km < 0:
        raise ValueError(f"ODOMETER_BASELINE ungültig: '{raw}' — Kilometerstand darf nicht negativ sein")
    return snapshot


class MileageService:
    def __init__(
        self,
        source: OdometerSource,
        store: SnapshotStore,
        seed: Snapshot | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now().astimezone(),
        cache_ttl: timedelta = DEFAULT_CACHE_TTL,
    ):
        self._source = source
        self._store = store
        self._seed = seed
        self._clock = clock
        self._cache_ttl = cache_ttl
        self._cached: OdometerReading | None = None
        self._cached_at: datetime | None = None

    def get_mileage(self) -> MileageResult:
        reading = self._read_odometer()
        self._store.add(Snapshot(reading.measured_at.date(), reading.km))

        start = self._start_snapshot(reading.measured_at.year)
        km = round(max(reading.km - start.km, 0.0), 1)
        return MileageResult(km=km, since=start.day, odometer_km=reading.km, measured_at=reading.measured_at)

    def _read_odometer(self) -> OdometerReading:
        # Kia-Abfrage höchstens alle cache_ttl, um das Tageskontingent zu schonen
        now = self._clock()
        if self._cached is None or now - self._cached_at >= self._cache_ttl:
            self._cached = self._source.get_odometer()
            self._cached_at = now
        return self._cached

    def _start_snapshot(self, year: int) -> Snapshot:
        snapshots = self._store.all()
        if self._seed is not None:
            snapshots.append(self._seed)
        new_year = date(year, 1, 1)

        before = [s for s in snapshots if s.day <= new_year]
        if before:
            return max(before, key=lambda s: s.day)
        return min((s for s in snapshots if s.day.year == year), key=lambda s: s.day)
