from fastapi import APIRouter

from app.api.v1 import (
    account_requests,
    assistant,
    audit_events,
    auth,
    calculations,
    comparisons,
    data_sources,
    formulations,
    ingredients,
    optimisations,
    prices,
    reference,
    sensitivity,
    settings,
    specifications,
    suppliers,
    system,
    users,
)

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(account_requests.router)
api_router.include_router(audit_events.router)
api_router.include_router(settings.router)
api_router.include_router(reference.router)
api_router.include_router(data_sources.router)
api_router.include_router(ingredients.router)
api_router.include_router(suppliers.router)
api_router.include_router(prices.router)
api_router.include_router(calculations.router)
api_router.include_router(formulations.router)
api_router.include_router(specifications.router)
api_router.include_router(optimisations.router)
api_router.include_router(comparisons.router)
api_router.include_router(sensitivity.router)
api_router.include_router(assistant.router)
