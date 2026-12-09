"""Idempotent bootstrap for Floci S3 bucket and least-privilege IAM user.

Uses administrative Floci credentials (separate from runtime API keys)
to ensure the target S3 bucket exists, create a dedicated application IAM
user with least-privilege S3 permissions, and optionally write the generated
access key into a local .env file without printing secrets.
"""

import argparse
import json
import os
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


APP_IAM_USER = "task-api-app-user"
APP_POLICY_NAME = "TaskApiS3LeastPrivilegePolicy"


def build_least_privilege_policy(bucket_name: str) -> dict:
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "AllowObjectReadWriteDeleteInAppBucket",
                "Effect": "Allow",
                "Action": [
                    "s3:PutObject",
                    "s3:GetObject",
                    "s3:DeleteObject",
                ],
                "Resource": f"arn:aws:s3:::{bucket_name}/*",
            },
            {
                "Sid": "AllowListAppBucketOnly",
                "Effect": "Allow",
                "Action": ["s3:ListBucket"],
                "Resource": f"arn:aws:s3:::{bucket_name}",
            },
        ],
    }


def read_env_map(env_path: Path) -> dict[str, str]:
    if not env_path.exists():
        return {}
    mapping: dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        mapping[k.strip()] = v.strip()
    return mapping


def upsert_env_keys(env_path: Path, updates: dict[str, str]) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                new_lines.append(f"{key}={updates[key]}")
                seen.add(key)
                continue
        new_lines.append(line)
    for key, value in updates.items():
        if key not in seen:
            new_lines.append(f"{key}={value}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap Floci bucket and IAM user")
    parser.add_argument("--endpoint", default=os.getenv("S3_PUBLIC_ENDPOINT_URL", "http://localhost:4566"))
    parser.add_argument("--bucket", default=os.getenv("S3_BUCKET_NAME", "task-api-files"))
    parser.add_argument("--region", default=os.getenv("AWS_REGION", "us-east-1"))
    parser.add_argument("--admin-key", default=os.getenv("ADMIN_AWS_ACCESS_KEY_ID", "test"))
    parser.add_argument("--admin-secret", default=os.getenv("ADMIN_AWS_SECRET_ACCESS_KEY", "test"))
    parser.add_argument("--write-env", type=Path, default=None)
    parser.add_argument("--rotate-key", action="store_true")
    args = parser.parse_args()

    s3_cfg = Config(signature_version="s3v4", s3={"addressing_style": "path"})
    s3 = boto3.client(
        "s3",
        endpoint_url=args.endpoint,
        aws_access_key_id=args.admin_key,
        aws_secret_access_key=args.admin_secret,
        region_name=args.region,
        config=s3_cfg,
    )
    iam = boto3.client(
        "iam",
        endpoint_url=args.endpoint,
        aws_access_key_id=args.admin_key,
        aws_secret_access_key=args.admin_secret,
        region_name=args.region,
    )

    # 1. Ensure S3 bucket exists
    try:
        s3.head_bucket(Bucket=args.bucket)
    except ClientError:
        s3.create_bucket(Bucket=args.bucket)
        print(f"Created bucket: {args.bucket}")
    else:
        print(f"Bucket ready: {args.bucket}")

    # 2. Ensure least-privilege IAM user exists
    try:
        iam.get_user(UserName=APP_IAM_USER)
    except ClientError:
        iam.create_user(UserName=APP_IAM_USER)
        print(f"Created IAM user: {APP_IAM_USER}")
    else:
        print(f"IAM user ready: {APP_IAM_USER}")

    # 3. Put/update inline least-privilege S3 policy
    policy_doc = json.dumps(build_least_privilege_policy(args.bucket))
    iam.put_user_policy(
        UserName=APP_IAM_USER,
        PolicyName=APP_POLICY_NAME,
        PolicyDocument=policy_doc,
    )
    print(f"Applied inline IAM policy: {APP_POLICY_NAME}")

    # 4. Ensure valid access key for the app user
    existing_keys = iam.list_access_keys(UserName=APP_IAM_USER)["AccessKeyMetadata"]
    existing_ids = {k["AccessKeyId"] for k in existing_keys}

    env_key_id = ""
    if args.write_env:
        env_key_id = read_env_map(args.write_env).get("AWS_ACCESS_KEY_ID", "")

    if not args.rotate_key and env_key_id and env_key_id != args.admin_key and env_key_id in existing_ids:
        print(f"Existing app IAM access key already active in {args.write_env}")
        return

    # Clear old keys before issuing a fresh pair (AWS max 2 keys per user)
    for k in existing_keys:
        iam.delete_access_key(UserName=APP_IAM_USER, AccessKeyId=k["AccessKeyId"])

    created = iam.create_access_key(UserName=APP_IAM_USER)["AccessKey"]
    print(f"Issued new least-privilege IAM access key ID: {created['AccessKeyId']}")

    if args.write_env:
        upsert_env_keys(
            args.write_env,
            {
                "AWS_ACCESS_KEY_ID": created["AccessKeyId"],
                "AWS_SECRET_ACCESS_KEY": created["SecretAccessKey"],
            },
        )
        print(f"Updated {args.write_env} with least-privilege IAM credentials.")


if __name__ == "__main__":
    main()
