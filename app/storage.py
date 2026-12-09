import boto3
from botocore.config import Config

from .config import settings


def create_s3_client(*, public_endpoint: bool = False):
    """Create a boto3 S3 client targeting internal or public S3 endpoint."""
    endpoint = (
        settings.s3_public_endpoint_url
        if public_endpoint
        else settings.s3_endpoint_url
    )

    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
        region_name=settings.aws_region,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
        ),
    )


def get_s3_client():
    """FastAPI dependency returning internal S3 client."""
    return create_s3_client(public_endpoint=False)


def get_public_s3_client():
    """FastAPI dependency returning public-endpoint S3 client for presigned URLs."""
    return create_s3_client(public_endpoint=True)
