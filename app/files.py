import logging
import uuid
from pathlib import Path
from typing import Annotated, Optional

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from . import db_models
from .config import settings
from .database import get_db
from .file_models import FileDownloadResponse, FileMetadataResponse
from .iam import authorize_action
from .security import get_current_user
from .storage import get_public_s3_client, get_s3_client


router = APIRouter(prefix="/files", tags=["files"])
logger = logging.getLogger("task_api.files")


def _log_file_event(event: str, *, user_id: int, file_id: int, size_bytes: Optional[int] = None) -> None:
    fields = {"user_id": user_id, "file_id": file_id}
    if size_bytes is not None:
        fields["size_bytes"] = size_bytes
    logger.info(event, extra={"fields": fields})

ALLOWED_FILE_SIGNATURES = {
    "application/pdf": b"%PDF-",
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
}


def get_owned_file(
    file_id: int,
    user_id: int,
    db: Session,
) -> db_models.StoredFile:
    stored_file = (
        db.query(db_models.StoredFile)
        .filter(
            db_models.StoredFile.id == file_id,
            db_models.StoredFile.user_id == user_id,
        )
        .first()
    )
    if stored_file is None:
        raise HTTPException(status_code=404, detail="File not found")
    return stored_file


@router.post(
    "/upload",
    response_model=FileMetadataResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_file(
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
    db: Session = Depends(get_db),
    s3=Depends(get_s3_client),
    file: UploadFile = File(...),
    task_id: Optional[int] = Query(default=None),
):
    authorize_action(current_user, "files:upload")
    if task_id is not None:
        owned_task = (
            db.query(db_models.Task)
            .filter(
                db_models.Task.id == task_id,
                db_models.Task.user_id == current_user.id,
            )
            .first()
        )
        if owned_task is None:
            raise HTTPException(status_code=404, detail="Task not found")

    content_type = (file.content_type or "").lower()
    expected_signature = ALLOWED_FILE_SIGNATURES.get(content_type)
    if expected_signature is None:
        raise HTTPException(
            status_code=415,
            detail="Supported file types are PDF, PNG, and JPEG",
        )

    max_bytes = settings.max_upload_bytes
    try:
        contents = file.file.read(max_bytes + 1)
    finally:
        file.file.close()

    if len(contents) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {max_bytes} byte upload limit",
        )

    if not contents or not contents.startswith(expected_signature):
        raise HTTPException(
            status_code=415,
            detail="File content does not match its declared file type",
        )

    supplied_name = (file.filename or "upload").replace("\\", "/")
    original_filename = Path(supplied_name).name[:255] or "upload"

    # Server-generated key prevents path traversal and key collisions.
    object_key = f"users/{current_user.id}/{uuid.uuid4().hex}"

    try:
        s3.put_object(
            Bucket=settings.s3_bucket_name,
            Key=object_key,
            Body=contents,
            ContentType=content_type,
        )
    except (BotoCoreError, ClientError):
        raise HTTPException(
            status_code=502,
            detail="Could not store the file",
        )

    record = db_models.StoredFile(
        user_id=current_user.id,
        task_id=task_id,
        object_key=object_key,
        original_filename=original_filename,
        content_type=content_type,
        size_bytes=len(contents),
    )
    db.add(record)

    try:
        db.commit()
        db.refresh(record)
    except Exception:
        db.rollback()
        try:
            s3.delete_object(
                Bucket=settings.s3_bucket_name,
                Key=object_key,
            )
        except (BotoCoreError, ClientError):
            pass
        raise HTTPException(
            status_code=500,
            detail="Could not save file metadata",
        )

    _log_file_event("file_uploaded", user_id=current_user.id, file_id=record.id, size_bytes=record.size_bytes)
    return record


@router.get("", response_model=list[FileMetadataResponse])
def list_files(
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
    db: Session = Depends(get_db),
):
    authorize_action(current_user, "files:read")
    return (
        db.query(db_models.StoredFile)
        .filter(db_models.StoredFile.user_id == current_user.id)
        .order_by(db_models.StoredFile.created_at.desc())
        .all()
    )


@router.get("/{file_id}", response_model=FileMetadataResponse)
def get_file_metadata(
    file_id: int,
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
    db: Session = Depends(get_db),
):
    authorize_action(current_user, "files:read")
    return get_owned_file(file_id, current_user.id, db)


@router.get("/{file_id}/download", response_model=FileDownloadResponse)
def get_download_url(
    file_id: int,
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
    db: Session = Depends(get_db),
    s3=Depends(get_public_s3_client),
):
    authorize_action(current_user, "files:download")
    stored_file = get_owned_file(file_id, current_user.id, db)

    try:
        url = s3.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": settings.s3_bucket_name,
                "Key": stored_file.object_key,
                "ResponseContentType": stored_file.content_type,
            },
            ExpiresIn=settings.s3_presigned_url_ttl_seconds,
        )
    except (BotoCoreError, ClientError):
        raise HTTPException(
            status_code=502,
            detail="Could not create a download link",
        )

    _log_file_event("file_download_url_issued", user_id=current_user.id, file_id=stored_file.id)
    return FileDownloadResponse(
        download_url=url,
        expires_in=settings.s3_presigned_url_ttl_seconds,
    )


@router.delete("/{file_id}")
def delete_file(
    file_id: int,
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
    db: Session = Depends(get_db),
    s3=Depends(get_s3_client),
):
    authorize_action(current_user, "files:delete")
    stored_file = get_owned_file(file_id, current_user.id, db)

    try:
        s3.delete_object(
            Bucket=settings.s3_bucket_name,
            Key=stored_file.object_key,
        )
    except (BotoCoreError, ClientError):
        raise HTTPException(
            status_code=502,
            detail="Could not delete file from storage",
        )

    db.delete(stored_file)
    db.commit()
    _log_file_event("file_deleted", user_id=current_user.id, file_id=file_id)
    return {"message": "File deleted"}
