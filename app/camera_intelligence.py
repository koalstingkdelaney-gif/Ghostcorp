"""Public ALPR location catalogue for GhostCorp.

This stores public map records and provenance only. It never stores vehicle plates,
images, a visitor's GPS trail, or private Flock network data.
"""
import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from .ai_intelligence import PrivateValidationRoute

SCHEMA = """
CREATE TABLE IF NOT EXISTS public_camera_locations (
 id TEXT PRIMARY KEY,
 source_id TEXT NOT NULL,
 source_name TEXT NOT NULL,
 source_url TEXT NOT NULL,
 latitude REAL NOT NULL,
 longitude REAL NOT NULL,
 camera_type TEXT NOT NULL DEFAULT 'ALPR',
 manufacturer TEXT NOT NULL DEFAULT 'unknown',
 operator TEXT NOT NULL DEFAULT '',
 direction_degrees REAL,
 confidence TEXT NOT NULL DEFAULT 'reported',
 status TEXT NOT NULL DEFAULT 'unverified',
 source_edited_at TEXT,
 imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
 UNIQUE(source_name, source_id)
);
CREATE INDEX IF NOT EXISTS public_camera_geo_idx
 ON public_camera_locations(latitude, longitude);
CREATE INDEX IF NOT EXISTS public_camera_vendor_idx
 ON public_camera_locations(manufacturer, camera_type);
CREATE TABLE IF NOT EXISTS public_camera_audit (
 id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
 camera_id TEXT NOT NULL, created_at TEXT NOT NULL
 DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
"""

class CameraRecordIn(BaseModel):
    source_id: str = Field(min_length=1, max_length=100)
    source_name: str = Field(min_length=2, max_length=80)
    source_url: str = Field(min_length=12, max_length=2048)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    camera_type: str = Field(default="ALPR", pattern=r"^(ALPR|ANPR|LPR|unknown)$")
    manufacturer: str = Field(default="unknown", max_length=80)
    operator: str = Field(default="", max_length=160)
    direction_degrees: float | None = Field(default=None, ge=0, lt=360)
    confidence: str = Field(default="reported", pattern=r"^(reported|community_confirmed|official_record|unverified)$")
    status: str = Field(default="unverified", pattern=r"^(unverified|reported_present|reported_removed|unknown)$")
    source_edited_at: str | None = Field(default=None, max_length=40)

    @field_validator("source_url")
    @classmethod
    def safe_source_url(cls, value):
        try:
            parsed = urlsplit(value)
            valid = (parsed.scheme == "https" and parsed.hostname and
                     not parsed.username and not parsed.password and
                     not parsed.query and not parsed.fragment and
                     not any(ord(c) < 32 or ord(c) == 127 for c in value))
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("source_url must be an HTTPS provenance URL without credentials, query, or fragment")
        return value

class CameraBatchIn(BaseModel):
    records: list[CameraRecordIn] = Field(min_length=1, max_length=500)

class CameraCatalogue:
    def __init__(self, path: str):
        self.uri = path == ":memory:"
        self.path = f"file:camera-catalogue-{uuid.uuid4()}?mode=memory&cache=shared" if self.uri else path
        if not self.uri:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._anchor = sqlite3.connect(self.path, uri=True, check_same_thread=False) if self.uri else None
        with self.connection() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.path, timeout=30, uri=self.uri)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def import_records(self, records, actor):
        outcomes = []
        with self.connection() as conn:
            for item in records:
                data = item.model_dump() if hasattr(item, "model_dump") else dict(item)
                ident = str(uuid.uuid4())
                conn.execute("""INSERT INTO public_camera_locations
                    (id,source_id,source_name,source_url,latitude,longitude,camera_type,
                     manufacturer,operator,direction_degrees,confidence,status,source_edited_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(source_name,source_id) DO UPDATE SET
                    source_url=excluded.source_url, latitude=excluded.latitude,
                    longitude=excluded.longitude, camera_type=excluded.camera_type,
                    manufacturer=excluded.manufacturer, operator=excluded.operator,
                    direction_degrees=excluded.direction_degrees,
                    confidence=excluded.confidence,status=excluded.status,
                    source_edited_at=excluded.source_edited_at""",
                    (ident,data["source_id"],data["source_name"],data["source_url"],
                     data["latitude"],data["longitude"],data["camera_type"],
                     data["manufacturer"],data["operator"],data["direction_degrees"],
                     data["confidence"],data["status"],data["source_edited_at"]))
                row=conn.execute("SELECT id FROM public_camera_locations WHERE source_name=? AND source_id=?",
                                 (data["source_name"],data["source_id"])).fetchone()
                camera_id=row["id"]
                conn.execute("INSERT INTO public_camera_audit(id,actor,action,camera_id) VALUES (?,?,?,?)",
                             (str(uuid.uuid4()),actor,"camera.imported_or_updated",camera_id))
                outcomes.append({"id":camera_id,"source_id":data["source_id"],"outcome":"upserted"})
        return outcomes

    def list_records(self, south, west, north, east, limit):
        clauses, params = [], []
        if south is not None:
            clauses.append("latitude BETWEEN ? AND ?"); params.extend([south,north])
            clauses.append("longitude BETWEEN ? AND ?"); params.extend([west,east])
        sql="SELECT * FROM public_camera_locations"
        if clauses: sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY latitude,longitude LIMIT ?"; params.append(limit)
        with self.connection() as conn:
            return [dict(row) for row in conn.execute(sql,params)]

def build_camera_router(catalogue, owner_gate, pause_gate, actor_for_request):
    router=APIRouter(prefix="/api/v1/cameras",tags=["Public camera transparency"],
                     dependencies=[Depends(owner_gate)], route_class=PrivateValidationRoute)

    @router.get("")
    def list_cameras(south: float | None = Query(None, ge=-90, le=90),
                     west: float | None = Query(None, ge=-180, le=180),
                     north: float | None = Query(None, ge=-90, le=90),
                     east: float | None = Query(None, ge=-180, le=180),
                     limit: int = Query(500, ge=1, le=2000)):
        supplied=[south,west,north,east]
        if any(v is not None for v in supplied) and not all(v is not None for v in supplied):
            raise HTTPException(422,"provide all four bounding-box coordinates")
        if south is not None and (south > north or west > east):
            raise HTTPException(422,"invalid bounding box; antimeridian-crossing boxes are not supported")
        items=catalogue.list_records(south,west,north,east,limit)
        return {"items":items,"count":len(items),"limit":limit,
                "scope":"publicly documented records only",
                "location_tracking":"not performed",
                "verification":"source details are owner-supplied and have not been independently verified",
                "public_distribution":"not enabled"}

    @router.post("/import")
    def import_cameras(payload: CameraBatchIn, request: Request):
        pause_gate()
        try:
            items=catalogue.import_records(payload.records,actor_for_request(request))
            return {"items":items,"count":len(items),"mode":"public_data_upsert"}
        except sqlite3.Error as exc:
            raise HTTPException(500,"camera catalogue write failed; details suppressed") from exc

    return router
