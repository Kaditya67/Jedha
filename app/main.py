from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware

from app.ai.registry import register_all_schemas
from app.core.config import get_app_settings
from app.core.errors import http422_error_handler, http_error_handler
from app.core.events import create_lifespan
from app.core.middleware import ResponseCacheMiddleware, SecurityHeadersMiddleware
from app.core.urls import router as api_router


def get_application() -> FastAPI:
    settings = get_app_settings()

    settings.configure_logging()

    # Register AI schemas for generic endpoint
    register_all_schemas()

    application = FastAPI(
        **settings.fastapi_kwargs,
        lifespan=create_lifespan(settings),
    )

    application.add_middleware(GZipMiddleware, minimum_size=1000)

    application.add_middleware(
        ResponseCacheMiddleware, max_age=60, cache_control="private"
    )

    origins = settings.allowed_hosts
    if origins == ["*"]:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    else:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=settings.allowed_cors_credentials,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    application.add_middleware(SecurityHeadersMiddleware)

    application.add_exception_handler(HTTPException, http_error_handler)
    application.add_exception_handler(RequestValidationError, http422_error_handler)

    application.include_router(api_router, prefix=settings.api_prefix)

    return application


app = get_application()
