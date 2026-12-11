"""Image storage service (docs/project-plan.md Day 8).

Handles object storage operations for listing images:
  - Uploads raw image bytes to SeaweedFS/S3 with a UUID-keyed object path.
  - Generates pre-signed GET URLs for image retrieval.
  - Never uses the original filename as the object key (security).

Object key format:  images/{listing_uuid}/{sort_order}_{image_uuid}.{ext}

docs/database-schema.md §3.6 — ListingImage.object_key
docs/api-specification.md §6.7 — presigned URL endpoint
docs/capabilities.md §11      — one-year retention / 410 Gone after deletion
"""

import uuid
from pathlib import PurePosixPath

import boto3
from botocore.exceptions import ClientError
from django.conf import settings


# Map MIME types to file extensions for clean object keys.
MIME_TO_EXT = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def _s3_client():
    """Return a boto3 S3 client pointed at the configured object store."""
    return boto3.client(
        "s3",
        endpoint_url=f"http://{settings.MINIO_ENDPOINT}",
        aws_access_key_id=settings.STORAGES["default"]["OPTIONS"]["access_key"],
        aws_secret_access_key=settings.STORAGES["default"]["OPTIONS"]["secret_key"],
        region_name="us-east-1",   # required by boto3; value is ignored by SeaweedFS
    )


def upload_image(
    file_obj,
    listing_id: str,
    sort_order: int,
    content_type: str = "image/jpeg",
) -> str:
    """Upload a file-like object and return the object_key.

    Args:
        file_obj:     Readable file-like object (Django InMemoryUploadedFile, etc.)
        listing_id:   The UUID of the parent Listing (as string).
        sort_order:   Position of this image in the listing (0-based).
        content_type: MIME type of the image.

    Returns:
        object_key: e.g. "images/abc123/0_def456.jpg"
    """
    ext = MIME_TO_EXT.get(content_type, "jpg")
    image_uuid = uuid.uuid4()
    object_key = f"images/{listing_id}/{sort_order}_{image_uuid}.{ext}"

    s3 = _s3_client()
    file_obj.seek(0)
    s3.upload_fileobj(
        file_obj,
        settings.MINIO_BUCKET_NAME,
        object_key,
        ExtraArgs={"ContentType": content_type},
    )
    return object_key


def generate_presigned_url(object_key: str, expires_in: int = 300) -> str | None:
    """Return a pre-signed GET URL valid for `expires_in` seconds (default 5 min).

    Returns None if the object does not exist in the store.
    The URL uses MINIO_PUBLIC_ENDPOINT so it is reachable from the browser,
    not the internal service hostname.
    """
    # Build a client using the public-facing endpoint for pre-signed URLs.
    public_client = boto3.client(
        "s3",
        endpoint_url=f"http://{settings.MINIO_PUBLIC_ENDPOINT}",
        aws_access_key_id=settings.STORAGES["default"]["OPTIONS"]["access_key"],
        aws_secret_access_key=settings.STORAGES["default"]["OPTIONS"]["secret_key"],
        region_name="us-east-1",
    )

    try:
        url = public_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.MINIO_BUCKET_NAME, "Key": object_key},
            ExpiresIn=expires_in,
        )
        return url
    except ClientError:
        return None


def delete_object(object_key: str) -> bool:
    """Delete an object from the store. Returns True on success."""
    s3 = _s3_client()
    try:
        s3.delete_object(Bucket=settings.MINIO_BUCKET_NAME, Key=object_key)
        return True
    except ClientError:
        return False


def ensure_bucket_exists():
    """Create the media bucket if it does not already exist.

    Called from MarketplaceConfig.ready() so the bucket is present on
    every container start without a manual step.
    """
    s3 = _s3_client()
    bucket = settings.MINIO_BUCKET_NAME
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in ("404", "NoSuchBucket"):
            s3.create_bucket(Bucket=bucket)
        # Any other error (e.g. network) is intentionally re-raised so the
        # container fails fast rather than silently skipping the bucket.
        else:
            raise
