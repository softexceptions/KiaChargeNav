"""
Speicher für Kilometerstand-Snapshots als JSON-Datei.

Pro Kalendertag wird genau ein Snapshot gehalten — der erste Wert des Tages
bleibt, spätere Messungen desselben Tages überschreiben ihn nicht.

Dateiformat: {"2026-11-03": 41575.5, ...}
"""

import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DEFAULT_STORE_PATH = "data/odometer.json"


@dataclass(frozen=True)
class Snapshot:
    day: date
    km: float


class OdometerStore:
    def __init__(self, path: Path | str):
        self._path = Path(path)

    def all(self) -> list[Snapshot]:
        """Alle Snapshots, aufsteigend nach Datum sortiert."""
        return [Snapshot(date.fromisoformat(day), km) for day, km in sorted(self._load().items())]

    def add(self, snapshot: Snapshot) -> None:
        """Speichert den Snapshot, sofern für diesen Tag noch keiner existiert."""
        data = self._load()
        key = snapshot.day.isoformat()
        if key in data:
            return
        data[key] = snapshot.km
        self._write(data)

    def _load(self) -> dict[str, float]:
        # Fehlende oder kaputte Datei → leerer Speicher statt Absturz
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(raw, dict):
            return {}
        data: dict[str, float] = {}
        for day, km in raw.items():
            try:
                date.fromisoformat(day)
                data[day] = float(km)
            except (TypeError, ValueError):
                continue  # einzelne ungültige Einträge überspringen
        return data

    def _write(self, data: dict[str, float]) -> None:
        # Atomar: erst in Temp-Datei schreiben, dann per replace austauschen
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_name(self._path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self._path)
