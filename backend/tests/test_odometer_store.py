from datetime import date

from services.odometer_store import OdometerStore, Snapshot


def test_leerer_speicher_ohne_datei(tmp_path):
    store = OdometerStore(tmp_path / "fehlt.json")
    assert store.all() == []


def test_snapshot_wird_gespeichert_und_wieder_gelesen(tmp_path):
    path = tmp_path / "data" / "odometer.json"  # Verzeichnis existiert noch nicht
    OdometerStore(path).add(Snapshot(date(2026, 11, 3), 41575.5))

    assert OdometerStore(path).all() == [Snapshot(date(2026, 11, 3), 41575.5)]


def test_erster_wert_eines_tages_bleibt(tmp_path):
    store = OdometerStore(tmp_path / "odometer.json")
    store.add(Snapshot(date(2026, 11, 3), 41575.5))
    store.add(Snapshot(date(2026, 11, 3), 41600.0))

    assert store.all() == [Snapshot(date(2026, 11, 3), 41575.5)]


def test_snapshots_sind_nach_datum_sortiert(tmp_path):
    store = OdometerStore(tmp_path / "odometer.json")
    store.add(Snapshot(date(2026, 11, 3), 41575.5))
    store.add(Snapshot(date(2026, 1, 1), 26600.0))

    assert [s.day for s in store.all()] == [date(2026, 1, 1), date(2026, 11, 3)]


def test_kaputte_datei_ergibt_leeren_speicher(tmp_path):
    path = tmp_path / "odometer.json"
    path.write_text("{kein json", encoding="utf-8")

    store = OdometerStore(path)
    assert store.all() == []
    store.add(Snapshot(date(2026, 11, 3), 41575.5))  # darf nicht abstürzen
    assert store.all() == [Snapshot(date(2026, 11, 3), 41575.5)]


def test_falsche_struktur_ergibt_leeren_speicher(tmp_path):
    path = tmp_path / "odometer.json"
    path.write_text('["liste statt objekt"]', encoding="utf-8")

    assert OdometerStore(path).all() == []


def test_keine_temp_datei_bleibt_liegen(tmp_path):
    store = OdometerStore(tmp_path / "odometer.json")
    store.add(Snapshot(date(2026, 11, 3), 41575.5))

    assert [p.name for p in tmp_path.iterdir()] == ["odometer.json"]


def test_ungueltige_einzeleintraege_werden_uebersprungen(tmp_path):
    path = tmp_path / "odometer.json"
    path.write_text('{"2026-11-03": 41575.5, "kein-datum": 1, "2026-11-04": "x"}', encoding="utf-8")

    assert OdometerStore(path).all() == [Snapshot(date(2026, 11, 3), 41575.5)]
