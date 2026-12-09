import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Annotated

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from .logging_config import configure_logging

configure_logging()
logger = logging.getLogger("task_api")

from . import db_models
from .auth import router as auth_router
from .config import settings
from .database import get_db
from .files import router as files_router
from .iam import authorize_action, router as iam_router
from .model import TaskCreate, TaskResponse, TaskUpdate
from .security import get_current_user
from .storage import get_s3_client


app = FastAPI(title="Cloud File & Task Management API")
app.include_router(auth_router)
app.include_router(iam_router)
app.include_router(files_router)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started_at = time.perf_counter()
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex

    try:
        response = await call_next(request)
    except Exception as exc:
        logger.error(
            "request_failed",
            extra={
                "fields": {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "error_type": type(exc).__name__,
                }
            },
        )
        raise

    elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
    response.headers["X-Request-ID"] = request_id

    logger.info(
        "request_completed",
        extra={
            "fields": {
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": elapsed_ms,
            }
        },
    )

    return response


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/health/ready")
def readiness(
    db: Session = Depends(get_db),
    s3=Depends(get_s3_client),
):
    checks = {"database": "ok", "storage": "ok"}

    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        checks["database"] = "error"
        logger.error(
            "readiness_check_failed",
            extra={"fields": {"component": "database", "error_type": type(exc).__name__}},
        )

    try:
        s3.head_bucket(Bucket=settings.s3_bucket_name)
    except (BotoCoreError, ClientError, Exception) as exc:
        checks["storage"] = "error"
        logger.error(
            "readiness_check_failed",
            extra={"fields": {"component": "storage", "error_type": type(exc).__name__}},
        )

    is_ready = all(value == "ok" for value in checks.values())
    status_code = status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=status_code,
        content={
            "status": "ready" if is_ready else "degraded",
            "checks": checks,
        },
    )


def _get_owned_task(
    task_id: int,
    user_id: int,
    db: Session,
) -> db_models.Task:
    task = (
        db.query(db_models.Task)
        .filter(
            db_models.Task.id == task_id,
            db_models.Task.user_id == user_id,
        )
        .first()
    )

    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    return task


@app.post("/tasks", response_model=TaskResponse, status_code=201)
def create_task(
    data: TaskCreate,
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
    db: Session = Depends(get_db),
):
    authorize_action(current_user, "tasks:create")
    new_task = db_models.Task(
        title=data.title,
        description=data.description,
        completed=data.completed,
        user_id=current_user.id,
    )
    db.add(new_task)
    db.commit()
    db.refresh(new_task)
    return new_task


@app.get("/tasks", response_model=list[TaskResponse])
def list_tasks(
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
    db: Session = Depends(get_db),
):
    authorize_action(current_user, "tasks:read")
    return (
        db.query(db_models.Task)
        .filter(db_models.Task.user_id == current_user.id)
        .all()
    )


@app.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: int,
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
    db: Session = Depends(get_db),
):
    authorize_action(current_user, "tasks:read")
    return _get_owned_task(task_id, current_user.id, db)


@app.put("/tasks/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: int,
    data: TaskUpdate,
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
    db: Session = Depends(get_db),
):
    authorize_action(current_user, "tasks:update")
    task = _get_owned_task(task_id, current_user.id, db)

    if data.title is not None:
        task.title = data.title
    if data.description is not None:
        task.description = data.description
    if data.completed is not None:
        task.completed = data.completed

    task.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return task


@app.delete("/tasks/{task_id}")
def delete_task(
    task_id: int,
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
    db: Session = Depends(get_db),
):
    authorize_action(current_user, "tasks:delete")
    task = _get_owned_task(task_id, current_user.id, db)

    db.delete(task)
    db.commit()
    return {"message": "Task deleted"}
