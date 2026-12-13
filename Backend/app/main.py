from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import (
    APIError,
    api_error_handler,
    http_error_handler,
    validation_error_handler,
)
from app.core.middleware import request_context_middleware
from app.core.observability import init_sentry
from app.features.approvals.router import router as admin_approvals_router
from app.features.audit.router import router as admin_audit_router
from app.features.auth.router import router as auth_router
from app.features.content.router import router as admin_content_router
from app.features.dashboard.router import router as admin_dashboard_router
from app.features.enquiries.router_admin import router as admin_enquiries_router
from app.features.enquiries.router_public import router as enquiries_router
from app.features.health.router import router as health_router
from app.features.media.router import router as admin_media_router
from app.features.public_site.router import router as public_content_router
from app.features.users.router import router as admin_users_router

init_sentry()

app = FastAPI(title="Leafclutch UK backend", docs_url=None, redoc_url=None, openapi_url=None)
app.middleware("http")(request_context_middleware)
app.add_exception_handler(APIError, api_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(StarletteHTTPException, http_error_handler)
app.include_router(health_router)
app.include_router(public_content_router)
app.include_router(enquiries_router)
app.include_router(auth_router)
app.include_router(admin_users_router)
app.include_router(admin_enquiries_router)
app.include_router(admin_content_router)
app.include_router(admin_approvals_router)
app.include_router(admin_media_router)
app.include_router(admin_audit_router)
app.include_router(admin_dashboard_router)
