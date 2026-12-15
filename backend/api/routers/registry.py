"""FastAPI router registration helper."""

from fastapi import FastAPI

from backend.api.routers import (
    alerts,
    applications,
    backup,
    candidate_profile,
    dashboard,
    emails,
    health,
    imap,
    interviews,
    llm,
    playbook,
    profile,
    theirstack_jobs,
    updates,
    workers,
)

ALL_ROUTERS = (
    health.router,
    dashboard.router,
    imap.router,
    applications.router,
    interviews.router,
    alerts.router,
    theirstack_jobs.router,
    playbook.router,
    profile.router,
    candidate_profile.router,
    llm.router,
    emails.router,
    backup.router,
    updates.router,
    workers.router,
)


def register_routers(app: FastAPI) -> None:
    for router in ALL_ROUTERS:
        app.include_router(router)
