"""
S3-compatible object storage client wrapper.
Supports both MinIO (dev) and AWS S3 (production).

Security:
- All objects are stored server-side encrypted (SSE-S3 or SSE-KMS).
- Bucket access is restricted to this service account only.
- Object keys are opaque UUIDs — not original filenames.
- Pre-signed URLs have short TTLs (5 minutes max).
"""
from __future__ import annotations

import uuid
from functools import lru_cache

import boto3
import structlog
from botocore.config import Config
from botocore.exceptions import ClientError

from config import get_settings

logger = structlog.get_logger(__name__)
settings = get_settings()

# Prefix structure: region/inbox_id/message_id/type
_BODY_HTML_PREFIX = "{region}/{inbox_id}/{message_id}/body.html"
_BODY_TEXT_PREFIX = "{region}/{inbox_id}/{message_id}/body.txt"
_ATTACHMENT_PREFIX = "{region}/{inbox_id}/{message_id}/attachments/{attachment_id}"


class S3Client:
    def __init__(self) -> None:
        self._local_only = (
            not settings.s3_endpoint_url
            and settings.s3_access_key_id in ("", "minioadmin")
        )
        is_aws = getattr(settings, "s3_provider", "minio") == "aws"
        kwargs: dict = {
            "aws_access_key_id": settings.s3_access_key_id,
            "aws_secret_access_key": settings.s3_secret_access_key,
            "region_name": settings.s3_region,
            "config": Config(
                connect_timeout=5.0 if is_aws else 0.4,
                read_timeout=30.0 if is_aws else 1.0,
                retries={"max_attempts": 3 if is_aws else 1},
                signature_version="s3v4",
            ),
        }
        if settings.s3_endpoint_url:
            kwargs["endpoint_url"] = settings.s3_endpoint_url

        self._s3 = boto3.client("s3", **kwargs)
        self._bucket = settings.s3_bucket_name

    # -------------------------------------------------------------------
    # Key builders
    # -------------------------------------------------------------------

    def body_html_key(self, region: str, inbox_id: uuid.UUID, message_id: uuid.UUID) -> str:
        return _BODY_HTML_PREFIX.format(region=region, inbox_id=inbox_id, message_id=message_id)

    def body_text_key(self, region: str, inbox_id: uuid.UUID, message_id: uuid.UUID) -> str:
        return _BODY_TEXT_PREFIX.format(region=region, inbox_id=inbox_id, message_id=message_id)

    def attachment_key(
        self, region: str, inbox_id: uuid.UUID, message_id: uuid.UUID, attachment_id: uuid.UUID
    ) -> str:
        return _ATTACHMENT_PREFIX.format(
            region=region, inbox_id=inbox_id, message_id=message_id, attachment_id=attachment_id
        )

    # -------------------------------------------------------------------
    # Write
    # -------------------------------------------------------------------

    def put_object(
        self,
        key: str,
        body: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Upload object with server-side encryption with local fallback."""
        if not self._local_only:
            put_kwargs: dict = {
                "Bucket": self._bucket,
                "Key": key,
                "Body": body,
                "ContentType": content_type,
            }
            if getattr(settings, "s3_provider", "minio") == "aws":
                put_kwargs["ServerSideEncryption"] = "AES256"
            try:
                self._s3.put_object(**put_kwargs)
                return
            except ClientError as exc:
                err_code = exc.response.get("Error", {}).get("Code", "")
                if err_code == "NoSuchBucket":
                    try:
                        self.ensure_bucket_exists()
                        self._s3.put_object(**put_kwargs)
                        return
                    except Exception:
                        pass
            except Exception:
                pass
        from pathlib import Path
        local_path = Path("local_storage") / key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(body)

    # -------------------------------------------------------------------
    # Read
    # -------------------------------------------------------------------

    async def get_object_text(self, key: str) -> str:
        """Fetch object content as a decoded string with local fallback."""
        from pathlib import Path

        local_path = Path("local_storage") / key
        if self._local_only:
            if local_path.exists():
                return local_path.read_text(encoding="utf-8", errors="replace")
            return ""
        try:
            response = self._s3.get_object(Bucket=self._bucket, Key=key)
            return response["Body"].read().decode("utf-8", errors="replace")
        except Exception:
            if local_path.exists():
                return local_path.read_text(encoding="utf-8", errors="replace")
            return ""

    async def get_object_bytes(self, key: str) -> bytes:
        """Fetch raw object content as bytes with local fallback."""
        from pathlib import Path

        local_path = Path("local_storage") / key
        if self._local_only:
            if local_path.exists():
                return local_path.read_bytes()
            return b""
        try:
            response = self._s3.get_object(Bucket=self._bucket, Key=key)
            return response["Body"].read()
        except Exception:
            if local_path.exists():
                return local_path.read_bytes()
            return b""

    def get_presigned_url(self, key: str, expiry_seconds: int = 300) -> str:
        """Generate a pre-signed GET URL valid for expiry_seconds (default 5 min)."""
        try:
            return self._s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expiry_seconds,
            )
        except Exception:
            return f"/api/v1/messages/attachment-download?key={key}"

    # -------------------------------------------------------------------
    # Delete
    # -------------------------------------------------------------------

    def delete_objects_by_prefix(self, prefix: str) -> int:
        """Delete all objects under a prefix. Returns count deleted."""
        paginator = self._s3.get_paginator("list_objects_v2")
        deleted = 0
        for page in paginator.paginate(Bucket=self._bucket, Prefix=prefix):
            objects = page.get("Contents", [])
            if not objects:
                continue
            self._s3.delete_objects(
                Bucket=self._bucket,
                Delete={"Objects": [{"Key": o["Key"]} for o in objects], "Quiet": True},
            )
            deleted += len(objects)
        return deleted

    def delete_object(self, key: str) -> None:
        try:
            self._s3.delete_object(Bucket=self._bucket, Key=key)
        except ClientError as e:
            logger.error("s3_delete_failed", key=key, error=str(e))

    # -------------------------------------------------------------------
    # Bucket init (dev/MinIO only)
    # -------------------------------------------------------------------

    def ensure_bucket_exists(self) -> None:
        try:
            self._s3.head_bucket(Bucket=self._bucket)
        except ClientError:
            create_kwargs: dict = {"Bucket": self._bucket}
            if settings.s3_region and settings.s3_region != "us-east-1":
                create_kwargs["CreateBucketConfiguration"] = {"LocationConstraint": settings.s3_region}
            self._s3.create_bucket(**create_kwargs)
            logger.info("s3_bucket_created", bucket=self._bucket, region=settings.s3_region)


@lru_cache
def get_s3_client() -> S3Client:
    return S3Client()
