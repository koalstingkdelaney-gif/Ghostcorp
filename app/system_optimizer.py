"""Stateless, consent-based advice from browser-supplied observations.

No local system inspection, collection into a database, or device changes.
"""
from typing import Annotated

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from .ai_intelligence import PrivateValidationRoute

ByteCount = Annotated[int, Field(strict=True, ge=0, le=10**16)]
Latency = Annotated[float, Field(ge=0, le=300000, allow_inf_nan=False, strict=True)]


class BrowserObservations(BaseModel):
    model_config = ConfigDict(extra='forbid')
    consent: StrictBool
    online: StrictBool | None = None
    storage_used_bytes: ByteCount | None = None
    storage_quota_bytes: ByteCount | None = None
    api_latency_ms: Latency | None = None

    @model_validator(mode='after')
    def check_observations(self):
        if not self.consent:
            raise ValueError('explicit consent required')
        if (self.storage_used_bytes is None) != (self.storage_quota_bytes is None):
            raise ValueError('storage usage and quota must be supplied together')
        if self.storage_quota_bytes == 0:
            raise ValueError('storage quota must be positive')
        return self


def recommendations(observations: BrowserObservations):
    result = []
    if observations.online is False:
        result.append({'id': 'offline', 'level': 'attention',
                       'message': 'The browser reports it is offline. Check your network connection and try again.'})
    elif observations.online is True:
        result.append({'id': 'online', 'level': 'info',
                       'message': 'The browser reports it is online; this does not prove every website is reachable.'})
    if observations.storage_quota_bytes is not None:
        ratio = observations.storage_used_bytes / observations.storage_quota_bytes
        if ratio >= 0.85:
            result.append({'id': 'browser_storage_high', 'level': 'attention',
                           'message': 'Estimated browser storage is near its reported quota. Review site storage in browser settings and back up important data before removing anything.'})
        else:
            result.append({'id': 'browser_storage', 'level': 'info',
                           'message': 'Estimated browser storage is below 85 percent of its reported quota.'})
    if observations.api_latency_ms is not None:
        if observations.api_latency_ms >= 800:
            result.append({'id': 'latency_high', 'level': 'attention',
                           'message': 'This single API response was slow. Repeat the test and check the connection; the result can also reflect server load.'})
        else:
            result.append({'id': 'latency', 'level': 'info',
                           'message': 'This single API response took less than 800 ms; results vary over time.'})
    if not result:
        result.append({'id': 'no_observations', 'level': 'info',
                       'message': 'No observations were supplied. Choose measurements to receive relevant suggestions.'})
    return {'suggestions': result, 'stored': False, 'changes_made': False,
            'limitations': 'Advice uses only supplied browser observations. Storage quota is not total disk space; latency is not a full device benchmark.'}


def build_optimizer_router():
    router = APIRouter(prefix='/api/system-hub/optimizer', tags=['System Hub'], route_class=PrivateValidationRoute)

    @router.post('/advice')
    def advice(payload: BrowserObservations, response: Response):
        response.headers['Cache-Control'] = 'no-store'
        return recommendations(payload)

    return router
