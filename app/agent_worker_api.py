"""Machine-authenticated worker lease endpoints.

These routes expose only lease maintenance for an already-authenticated,
division-scoped machine agent. They never accept owner/admin credentials.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field


class TaskClaimIn(BaseModel):
    class Config:
        extra = "forbid"

    lease_seconds: int = Field(default=300, ge=30, le=3600)
    task_type: str | None = Field(default=None, min_length=1, max_length=64)


class TaskCompleteIn(BaseModel):
    class Config:
        extra = "forbid"

    lease_token: str = Field(min_length=32, max_length=256)
    result: dict = Field(default_factory=dict)


class LeaseRenewIn(BaseModel):
    class Config:
        extra = "forbid"

    lease_token: str = Field(min_length=32, max_length=256)
    lease_seconds: int = Field(default=300, ge=30, le=3600)


class LeaseReleaseIn(BaseModel):
    class Config:
        extra = "forbid"

    lease_token: str = Field(min_length=32, max_length=256)
    reason: str = Field(default="worker shutdown", min_length=1, max_length=1000)


class TaskFailIn(BaseModel):
    class Config:
        extra = "forbid"

    lease_token: str = Field(min_length=32, max_length=256)
    error: str = Field(min_length=1, max_length=1000)


def build_agent_worker_router(runtime, require_agent, guard_mutation):
    router = APIRouter(prefix="/api/runtime", tags=["agent-workers"])

    @router.post("/tasks/claim")
    def claim_task(payload: TaskClaimIn, agent: dict = Depends(require_agent)):
        guard_mutation()
        try:
            task = runtime.claim(agent, payload.lease_seconds, task_type=payload.task_type)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return task or {"outcome": "no_matching_task"}

    @router.post("/tasks/{task_id}/complete")
    def complete_task(
        task_id: int, payload: TaskCompleteIn,
        agent: dict = Depends(require_agent),
    ):
        try:
            completed = runtime.complete(
                agent, task_id, payload.lease_token, payload.result
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not completed:
            raise HTTPException(409, "task lease invalid, expired, or outside agent division")
        return {"outcome": "completed"}

    @router.post("/tasks/{task_id}/renew")
    def renew_task_lease(
        task_id: int,
        payload: LeaseRenewIn,
        agent: dict = Depends(require_agent),
    ):
        guard_mutation()
        expires_at = runtime.renew_lease(
            agent, task_id, payload.lease_token, payload.lease_seconds
        )
        if expires_at is None:
            raise HTTPException(409, "task lease invalid, expired, or outside agent division")
        return {"outcome": "renewed", "lease_expires_at": expires_at}

    @router.post("/tasks/{task_id}/release")
    def release_task_lease(
        task_id: int,
        payload: LeaseReleaseIn,
        agent: dict = Depends(require_agent),
    ):
        # Releasing is cleanup, so it remains available during a global pause.
        released = runtime.release_lease(
            agent, task_id, payload.lease_token, payload.reason
        )
        if not released:
            raise HTTPException(409, "task lease invalid, expired, or outside agent division")
        return {"outcome": "released"}

    @router.post("/tasks/{task_id}/fail")
    def fail_task(
        task_id: int,
        payload: TaskFailIn,
        agent: dict = Depends(require_agent),
    ):
        # Failure release remains available during the global pause so a
        # worker can relinquish a lease without starting or extending work.
        try:
            outcome = runtime.fail(agent, task_id, payload.lease_token, payload.error)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if outcome is None:
            raise HTTPException(409, "task lease invalid, expired, or outside agent division")
        return {"outcome": outcome}

    return router
