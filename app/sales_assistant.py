"""Owner-only, deterministic guidance for the existing service pipeline.

The assistant reads existing status and does not contact customers, generate
claims, execute tasks, or alter any request. It is not a hosted AI service.
"""
from fastapi import APIRouter, Depends, HTTPException

from .ai_intelligence import PrivateValidationRoute


def build_sales_assistant_router(get_workflow, owner_gate):
    router = APIRouter(prefix="/api/service/requests", tags=["Service assistance"],
                       dependencies=[Depends(owner_gate)], route_class=PrivateValidationRoute)

    @router.get("/{request_id}/next-step")
    def next_step(request_id: int):
        try:
            return get_workflow().next_step(request_id)
        except LookupError as exc:
            raise HTTPException(404, "service request not found") from exc

    return router
