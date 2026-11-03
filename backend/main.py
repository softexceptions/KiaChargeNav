import os
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime
from functools import lru_cache
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from services.charging_service import find_nearest, parse_max_radius
from services.kia_client import KiaClient
from services.mileage_service import MileageService, parse_baseline
from services.odometer_store import DEFAULT_STORE_PATH, OdometerStore

load_dotenv()


@lru_cache
def get_kia_client() -> KiaClient:
    # Zugangsdaten nur aus der Umgebung; der Login passiert erst beim ersten Kia-Aufruf.
    return KiaClient(
        username=os.environ.get("KIA_USERNAME", ""),
        password=os.environ.get("KIA_PASSWORD", ""),
        pin=os.environ.get("KIA_PIN", ""),
        vehicle_id=os.environ.get("KIA_VEHICLE_ID", ""),
    )


@lru_cache
def get_mileage_service() -> MileageService:
    # Singleton, damit der 15-Minuten-Cache über Requests hinweg wirkt.
    return MileageService(
        source=get_kia_client(),
        store=OdometerStore(os.environ.get("ODOMETER_STORE_PATH") or DEFAULT_STORE_PATH),
        seed=parse_baseline(os.environ.get("ODOMETER_BASELINE", "")),
    )


@lru_cache
def get_max_radius_km() -> float:
    return parse_max_radius(os.environ.get("SEARCH_MAX_RADIUS_KM", ""))


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_mileage_service()  # ungültiges ODOMETER_BASELINE → Fehler schon beim Start
    get_max_radius_km()  # ungültiges SEARCH_MAX_RADIUS_KM → Fehler schon beim Start
    yield


app = FastAPI(title="KiaChargeNav Backend", lifespan=lifespan)


def require_api_key(x_api_key: Annotated[str, Header()]) -> None:
    expected = os.environ.get("API_KEY", "")
    if not expected or not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Unauthorized")


class SendRequest(BaseModel):
    name: str
    address: str
    lat: float
    lon: float


@app.post("/send", dependencies=[Depends(require_api_key)])
def send_destination(
    req: SendRequest,
    kia: Annotated[KiaClient, Depends(get_kia_client)],
):
    if os.environ.get("DRY_RUN", "false").lower() == "true":
        return {"status": "sent", "message_id": "dry-run"}

    try:
        msg_id = kia.send_destination(req.name, req.address, req.lat, req.lon)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"status": "sent", "message_id": msg_id}


class FindRequest(BaseModel):
    lat: float
    lon: float
    heading: float
    network: str
    radius_km: float = Field(default=15.0, gt=0)  # Start-Radius, wird bis zum Maximum erweitert


@app.post("/find", dependencies=[Depends(require_api_key)])
def find_station(
    req: FindRequest,
    max_radius_km: Annotated[float, Depends(get_max_radius_km)],
):
    try:
        result = find_nearest(
            lat=req.lat,
            lon=req.lon,
            heading=req.heading,
            network=req.network,
            radius_km=req.radius_km,
            max_radius_km=max_radius_km,
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Ladestation-API nicht erreichbar: {e}")
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"Keine {req.network}-Station im Umkreis von {max_radius_km:g} km gefunden.",
        )
    station = result.station
    return {
        "name": station.name,
        "address": station.address,
        "lat": station.lat,
        "lon": station.lon,
        "distance_km": round(station.distance_km, 1),
        "heading_diff_deg": round(station.heading_diff_deg, 1),
        "operator": station.operator,
        "search_radius_km": result.search_radius_km,
    }


class MileageResponse(BaseModel):
    km: float
    since: date
    odometer_km: float
    measured_at: datetime


@app.get("/stats/mileage", response_model=MileageResponse, dependencies=[Depends(require_api_key)])
def get_mileage(service: Annotated[MileageService, Depends(get_mileage_service)]):
    try:
        result = service.get_mileage()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Fahrzeug nicht erreichbar: {e}")
    return MileageResponse(
        km=result.km,
        since=result.since,
        odometer_km=result.odometer_km,
        measured_at=result.measured_at,
    )


@app.get("/health")
def health():
    return {"status": "ok"}
