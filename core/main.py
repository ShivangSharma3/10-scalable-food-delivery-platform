import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from delivery.api import router
from delivery.catalog import Conflict
from delivery.store import Store


def create_app(path=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(path or os.getenv("FOOD_DB","data/food.db"))
        yield

    app = FastAPI(title="Feast · Food delivery",lifespan=lifespan)
    app.include_router(router)
    app.mount("/ui",StaticFiles(directory=Path(__file__).resolve().parents[1]/"frontend",html=True),name="ui")

    @app.get("/",include_in_schema=False)
    def home():
        return RedirectResponse("/ui/")

    @app.exception_handler(Conflict)
    async def conflict(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=409)

    return app


app = create_app()
