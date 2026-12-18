from fastapi import FastAPI

from structa_api import health


def create_app() -> FastAPI:
    app = FastAPI(title="Structa API", version="0.0.0")
    app.include_router(health.router)
    return app


app = create_app()
