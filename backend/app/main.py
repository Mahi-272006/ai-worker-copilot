
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, TimeoutError as SQLAlchemyTimeoutError

from app.api.health import router as health_router
from app.api.auth import router as auth_router
from app.core.config import get_settings
from app.api.evidence import router as evidence_router
from app.api.supervisor import router as supervisor_router
from app.api.task_workflow import router as task_workflow_router

app = FastAPI(
    title="AI for Every Worker",
    version="0.1.0",
)

logger = logging.getLogger(__name__)


async def database_unavailable(request: Request, exc: Exception):
    logger.warning("Database operation unavailable category=%s", type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database temporarily unavailable."})


app.add_exception_handler(OperationalError, database_unavailable)
app.add_exception_handler(SQLAlchemyTimeoutError, database_unavailable)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().frontend_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")

app.include_router(evidence_router, prefix="/api")
app.include_router(supervisor_router, prefix="/api")
app.include_router(task_workflow_router, prefix="/api")
