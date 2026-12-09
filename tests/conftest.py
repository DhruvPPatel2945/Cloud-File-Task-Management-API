# Set test-only configuration before importing the application.
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite://"
os.environ["JWT_SECRET_KEY"] = "test-only-secret-key-that-is-at-least-32-characters"
os.environ["JWT_ALGORITHM"] = "HS256"
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "30"
os.environ["LOG_LEVEL"] = "CRITICAL"
os.environ["S3_ENDPOINT_URL"] = "http://localhost:4566"
os.environ["S3_PUBLIC_ENDPOINT_URL"] = "http://localhost:4566"
os.environ["S3_BUCKET_NAME"] = "test-task-files"
os.environ["AWS_ACCESS_KEY_ID"] = "test"
os.environ["AWS_SECRET_ACCESS_KEY"] = "test"
os.environ["AWS_REGION"] = "us-east-1"
os.environ["S3_PRESIGNED_URL_TTL_SECONDS"] = "60"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.storage import get_public_s3_client, get_s3_client


TEST_ENGINE = create_engine(
    "sqlite+pysqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=TEST_ENGINE,
)


class FakeS3Client:
    """In-memory S3 double for fast, deterministic unit tests."""

    def __init__(self, endpoint_url: str = "http://localhost:4566"):
        self.endpoint_url = endpoint_url
        self.objects: dict[tuple[str, str], dict] = {}
        self.fail_on_put = False
        self.fail_on_delete = False
        self.fail_on_presign = False
        self.fail_on_head = False

    def head_bucket(self, *, Bucket: str):
        if self.fail_on_head:
            from botocore.exceptions import ClientError

            raise ClientError(
                {"Error": {"Code": "NoSuchBucket", "Message": "Simulated missing bucket"}},
                "HeadBucket",
            )
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str):
        if self.fail_on_put:
            from botocore.exceptions import ClientError

            raise ClientError(
                {"Error": {"Code": "InternalError", "Message": "Simulated S3 failure"}},
                "PutObject",
            )
        self.objects[(Bucket, Key)] = {"Body": Body, "ContentType": ContentType}

    def delete_object(self, *, Bucket: str, Key: str):
        if self.fail_on_delete:
            from botocore.exceptions import ClientError

            raise ClientError(
                {"Error": {"Code": "InternalError", "Message": "Simulated S3 delete failure"}},
                "DeleteObject",
            )
        self.objects.pop((Bucket, Key), None)

    def generate_presigned_url(
        self,
        ClientMethod: str,
        Params: dict,
        ExpiresIn: int,
    ) -> str:
        if self.fail_on_presign:
            from botocore.exceptions import ClientError

            raise ClientError(
                {"Error": {"Code": "InternalError", "Message": "Simulated presign failure"}},
                "GetObject",
            )
        bucket = Params["Bucket"]
        key = Params["Key"]
        return (
            f"{self.endpoint_url}/{bucket}/{key}"
            f"?X-Amz-Expires={ExpiresIn}&X-Amz-Signature=fake-sig"
        )


@pytest.fixture
def fake_s3():
    return FakeS3Client()


@pytest.fixture
def db_session():
    with TestingSessionLocal() as session:
        yield session


@pytest.fixture
def client(fake_s3):
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_s3_client] = lambda: fake_s3
    app.dependency_overrides[get_public_s3_client] = lambda: fake_s3

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=TEST_ENGINE)
