"""Owner-only HTTP routes for the initial free-only AI Hive dispatch."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .openrouter_gateway import OpenRouterGateway, OpenRouterPolicyError


class HiveDispatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=1, max_length=12000)
    model_ids: list[str] = Field(min_length=1, max_length=4)
    privacy_class: str = Field(default="public", pattern=r"^public$")


def build_router(gateway: OpenRouterGateway, owner_gate, pause_gate, actor_for_request):
    router = APIRouter(
        prefix="/api/v1/ai/hive",
        tags=["AI Hive"],
        dependencies=[Depends(owner_gate)],
    )

    @router.get("/status")
    def status():
        return gateway.status()

    @router.post("/dispatch")
    def dispatch(payload: HiveDispatchInput, request: Request):
        pause_gate()
        try:
            result = gateway.dispatch(
                prompt=payload.prompt,
                model_ids=payload.model_ids,
                privacy_class=payload.privacy_class,
            )
        except OpenRouterPolicyError as exc:
            raise HTTPException(409, str(exc)) from exc
        # Actor identity is deliberately not included in the prompt or provider
        # request. The caller can correlate this operation from the API logs.
        result["actor"] = actor_for_request(request)
        return result

    return router
