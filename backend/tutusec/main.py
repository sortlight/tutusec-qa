import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import __version__
from .config import get_settings
from .routes import applications, assessments, findings, system

log = logging.getLogger("tutusec.api")
MAX_JSON = 64 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = get_settings()
    s.require_secrets()
    s.ensure_dirs()
    yield


docs = get_settings().api_docs
app = FastAPI(title="TutuSec QA API", version=__version__, lifespan=lifespan, docs_url="/api/docs" if docs else None, redoc_url=None, openapi_url="/api/openapi.json" if docs else None,
              description="Application quality and security testing. Sign in with POST /api/session, then send the token as a Bearer credential.")


@app.middleware("http")
async def guard(request: Request, call_next):
    is_upload = request.method == "POST" and request.url.path.endswith("/artifacts")
    if not is_upload and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        length = request.headers.get("content-length", "0")
        if "transfer-encoding" in request.headers or not length.isdigit() or int(length) > MAX_JSON:
            return JSONResponse({"detail": "The request is too large"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers.setdefault("Cache-Control", "no-store")
    if not request.url.path.startswith("/api/docs"):
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return response


# Added after the guard so it is outermost and error responses also carry CORS headers
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_list, allow_credentials=False, max_age=600,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"], expose_headers=["Content-Disposition"])


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, exc: RequestValidationError):
    # Never echo the submitted value: it could be a credential
    errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"].removeprefix("Value error, ")} for e in exc.errors()]
    text = "; ".join(f"{e['field']}: {e['message']}" if e["field"] else e["message"] for e in errors)
    return JSONResponse({"detail": text, "errors": errors}, 422)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    log.error("unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on the server. The server log has the details."}, 500)


for r in (system, applications, assessments, findings):
    app.include_router(r.router, prefix="/api")
