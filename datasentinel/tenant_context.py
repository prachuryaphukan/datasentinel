"""Thread-safe tenant context using contextvars for multi-tenant isolation."""

import contextvars
from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware

# Context variable holding the current tenant ID
_current_tenant_id: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "current_tenant_id", default=None
)


def get_current_tenant_id() -> int | None:
    """Get the current tenant ID from context."""
    return _current_tenant_id.get()


def set_current_tenant_id(tenant_id: int | None):
    """Set the current tenant ID in context."""
    _current_tenant_id.set(tenant_id)


def require_tenant_id() -> int:
    """Get the current tenant ID or raise if not set."""
    tid = _current_tenant_id.get()
    if tid is None:
        raise RuntimeError("No tenant context set. Ensure X-Tenant-Id header is provided.")
    return tid


class TenantMiddleware(BaseHTTPMiddleware):
    """
    Extracts X-Tenant-Id from request headers and sets it in context.
    Routes under /api/ require a tenant ID; others (dashboard, docs) do not.
    """

    # Paths that don't require tenant context
    EXEMPT_PREFIXES = ("/docs", "/openapi", "/dashboard", "/static", "/api/tenants", "/api/stats")

    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # Check if path is exempt
        is_exempt = any(path.startswith(prefix) for prefix in self.EXEMPT_PREFIXES)

        tenant_header = request.headers.get("X-Tenant-Id")

        if tenant_header:
            try:
                tenant_id = int(tenant_header)
                set_current_tenant_id(tenant_id)
            except ValueError:
                return HTTPException(status_code=400, detail="X-Tenant-Id must be an integer")
        elif not is_exempt and path.startswith("/api/"):
            # API routes that aren't exempt require tenant ID
            from starlette.responses import JSONResponse
            return JSONResponse(
                status_code=400,
                content={"detail": "X-Tenant-Id header is required"}
            )
        else:
            set_current_tenant_id(None)

        try:
            response = await call_next(request)
            return response
        finally:
            set_current_tenant_id(None)
