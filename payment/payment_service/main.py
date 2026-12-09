"""FastAPI application entry point for the Payment service."""

from fastapi import FastAPI, HTTPException
from quickship_security.logging import install_secret_redaction
from sqlalchemy import text

from payment_service.infrastructure.persistence.session import get_engine
from payment_service.presentation.api.errors import install_error_handling
from payment_service.presentation.api.internal_routes import router as internal_router
from payment_service.presentation.api.routes import router


def create_app() -> FastAPI:
    """Create the Payment API with versioned routes and OpenAPI docs."""
    app = FastAPI(
        title="QuickShip Payment API",
        version="1.0.0",
        description="Independent Payment service API.",
        docs_url="/api/v1/docs",
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
    )
    app.include_router(router, prefix="/api/v1")
    app.include_router(internal_router)
    install_error_handling(app)
    install_secret_redaction()

    @app.get("/health/live", include_in_schema=False)
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", include_in_schema=False)
    def ready() -> dict[str, str]:
        try:
            with get_engine().connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Payment database unavailable") from exc
        return {"status": "ready"}

    return app


app = create_app()
