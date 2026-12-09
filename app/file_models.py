from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class FileMetadataResponse(BaseModel):
    id: int
    original_filename: str
    content_type: str
    size_bytes: int
    task_id: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FileDownloadResponse(BaseModel):
    download_url: str
    expires_in: int
