from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api import api_router
from app.core.config import settings
from app.core.database import Base, engine, SessionLocal
from app.core.rate_limits import limiter
from app.models.bootstrap import BootstrapState
from app.models.user import User, UserRole
from sqlalchemy.exc import IntegrityError

@asynccontextmanager
async def lifespan(app: FastAPI):
    # In production, use Alembic migrations instead of create_all(). This
    # keeps local/dev spins zero-config.
    if settings.ENVIRONMENT != "production":
        Base.metadata.create_all(bind=engine)
    # Preserve the one-time setup invariant on pre-existing installations.
    # Competing startup processes are serialized by the marker primary key.
    with SessionLocal(bind=engine) as db:
        if db.get(BootstrapState, 1) is None:
            admin = db.query(User).filter(User.role == UserRole.ADMIN).order_by(User.id).first()
            if admin is not None:
                db.add(BootstrapState(id=1, administrator_id=admin.id))
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    description=(
        "GhostScan — reconnaissance dashboard for authorized security "
        "assessments and lab environments. Discovery, organization, and "
        "visualization only; no exploit execution or credential attacks."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-GhostScan-Authorization"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    if settings.ENVIRONMENT == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError):
    # FastAPI normally echoes rejected input. Never reflect an invitation code.
    if request.url.path == f"{settings.API_V1_PREFIX}/organization-invitations/accept":
        return JSONResponse(status_code=422, content={"detail": "Invalid invitation request"}, headers={"Cache-Control": "no-store"})
    return await request_validation_exception_handler(request, exc)


app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok", "service": settings.PROJECT_NAME}
