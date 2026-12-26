from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
}


def is_cross_site(request: Request) -> bool:
    """True when a browser sent this request on behalf of another site.

    The frontend is always served from the app's own origin, so a
    state-changing request from anywhere else is a CSRF attempt — e.g. a
    page elsewhere auto-submitting a form to POST /api/backup/reset-all,
    which needs no body and so isn't stopped by FastAPI's JSON
    content-type check. Browsers attach cached Basic Auth credentials to
    such requests, so the optional gate doesn't help either.

    Sec-Fetch-Site (sent by every current browser) is decisive when
    present; Origin is the fallback for older ones. A request with
    neither — curl, an MCP client, a script — isn't a browser acting for
    another site and is let through, so non-browser clients keep working.
    """
    fetch_site = request.headers.get("sec-fetch-site")
    if fetch_site is not None:
        return fetch_site in ("cross-site", "same-site")
    origin = request.headers.get("origin")
    if origin is None:
        return False
    if origin == "null":
        return True
    return urlsplit(origin).netloc != request.headers.get("host", "")


def setup_security(app: FastAPI) -> None:
    @app.middleware("http")
    async def csrf_and_security_headers(request: Request, call_next):
        if request.method in UNSAFE_METHODS and is_cross_site(request):
            response = JSONResponse(status_code=403, content={"detail": "Cross-site request rejected"})
        else:
            response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response
