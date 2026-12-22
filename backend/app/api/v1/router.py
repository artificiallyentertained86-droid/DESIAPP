from fastapi import APIRouter

from app.api.v1 import auth, foods, health, me, meals, reports, scans

api_router = APIRouter(prefix="/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(foods.router)
api_router.include_router(meals.router)
api_router.include_router(scans.router)
api_router.include_router(reports.router)
