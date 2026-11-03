"""
Kia API Test-Script — gefahrene Kilometer seit Jahresbeginn

Rein lesend: verändert nichts am Fahrzeug oder Account.
Prüft zwei Wege für "km seit Jahresbeginn":
  A) Kilometerstand (odometer) aus dem gecachten Fahrzeugstatus
  B) Summe der Monatsstatistiken (update_month_trip_info) Januar bis heute

Zusätzlich wird abgetastet, wie weit Kia Monatsdaten zurück speichert.

Start (aus dem Projekt-Root):
  backend/.venv/bin/python kia_mileage_test.py
"""

import datetime
import os
from pathlib import Path
from dotenv import load_dotenv
from hyundai_kia_connect_api import VehicleManager

# Backend-.env nutzen — dort liegt der aktuelle Refresh Token
load_dotenv(Path(__file__).parent / "backend" / ".env")

USERNAME = os.environ["KIA_USERNAME"]
PASSWORD = os.environ["KIA_PASSWORD"]
PIN = os.environ.get("KIA_PIN", "")
VEHICLE_ID = os.environ.get("KIA_VEHICLE_ID", "")

# Region 1 = Europa, Brand 1 = Kia
vm = VehicleManager(
    region=1,
    brand=1,
    username=USERNAME,
    password=PASSWORD,
    pin=PIN,
    language="de",
)

# --- Schritt 1: Einloggen & gecachten Status holen (weckt das Auto nicht) ---
print("Einloggen...")
vm.check_and_refresh_token()
vm.update_all_vehicles_with_cached_state()

if not VEHICLE_ID:
    VEHICLE_ID = list(vm.vehicles.keys())[0]
vehicle = vm.get_vehicle(VEHICLE_ID)
print(f"Fahrzeug: {vehicle.name} ({vehicle.model})")

# --- Schritt 2 (Variante A): Kilometerstand ---
print("\n=== A) Kilometerstand ===")
print(f"  odometer:        {vehicle.odometer} {vehicle.odometer_unit}")
print(f"  Stand vom:       {vehicle.last_updated_at}")
print("  → Für 'km seit 01.01.' wird zusätzlich der Stand vom 01.01. benötigt.")

# --- Schritt 3 (Variante B): Monatsstatistiken des laufenden Jahres ---
today = datetime.date.today()
print(f"\n=== B) Monatsstatistiken {today.year} ===")
print(f"  {'Monat':<8} {'Distanz':>10} {'Fahrtage':>9} {'Fahrten':>8} {'Fahrzeit':>10}")

total_km = 0.0
missing: list[str] = []

for month in range(1, today.month + 1):
    yyyymm = f"{today.year}{month:02d}"
    try:
        vm.update_month_trip_info(VEHICLE_ID, yyyymm)
    except Exception as e:
        print(f"  {yyyymm:<8} FEHLER: {e}")
        missing.append(yyyymm)
        continue

    info = vehicle.month_trip_info
    if info is None or info.summary is None:
        # Library setzt month_trip_info=None, wenn Kia 0 Fahrtage meldet
        print(f"  {yyyymm:<8} {'— keine Daten —':>10}")
        missing.append(yyyymm)
        continue

    s = info.summary
    trips = sum(d.trip_count or 0 for d in info.day_list)
    total_km += s.distance or 0
    print(
        f"  {yyyymm:<8} {s.distance or 0:>7} km {len(info.day_list):>9} "
        f"{trips:>8} {s.drive_time or 0:>6} min"
    )

print(f"\n  Summe {today.year}: {total_km:.1f} km")
if missing:
    print(f"  Monate ohne Daten: {', '.join(missing)}")

# --- Schritt 4: Wie weit reicht die Historie zurück? ---
print("\n=== Historie abtasten (Vorjahr) ===")
for yyyymm in (f"{today.year - 1}12", f"{today.year - 1}06", f"{today.year - 1}01"):
    try:
        vm.update_month_trip_info(VEHICLE_ID, yyyymm)
        info = vehicle.month_trip_info
        if info is None or info.summary is None:
            print(f"  {yyyymm}: keine Daten")
        else:
            print(f"  {yyyymm}: {info.summary.distance} km")
    except Exception as e:
        print(f"  {yyyymm}: FEHLER: {e}")

# --- Auswertung ---
print("\n=== Vergleich ===")
print("  Wenn du den Kilometerstand vom 01.01. kennst (Foto, Werkstattrechnung, Fahrtenbuch):")
print(f"    odometer jetzt − Stand 01.01. sollte ≈ {total_km:.0f} km ergeben.")
print("  Große Abweichung → Monatsstatistik unvollständig → Variante A (Odometer) nehmen.")
