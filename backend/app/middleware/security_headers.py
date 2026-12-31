"""Browser security headers on everything the API answers.

Only the ones the reverse proxy doesn't add already (see deployment/nginx),
so none is sent twice. The pages themselves get theirs from
frontend/public/serve.json.
"""
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
# JSON, images, videos and PDFs: nothing here should ever run a script or be
# framed by another site.
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; img-src 'self'; media-src 'self'; object-src 'self'; "
    "style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
)
# Its interactive pages load their own scripts from a CDN.
_DOCS = ("/api/docs", "/api/redoc")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["Permissions-Policy"] = PERMISSIONS_POLICY
        if not request.url.path.startswith(_DOCS):
            response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        # Only over https: a developer's http://localhost must stay reachable.
        if request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response
