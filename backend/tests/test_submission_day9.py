"""Day 9 acceptance tests — Listing submission API & job status.

Run:  docker compose exec django pytest tests/test_submission_day9.py -v
"""
import io
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import CustomUser
from jobs.models import AnalysisJob, ModelVersion
from marketplace.models import Listing, Seller
from platforms.models import Platform, PlatformCredential
from platforms.services.key_service import generate_api_key, generate_webhook_secret


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _small_jpeg():
    """Return a minimal JPEG bytes object (1x1 white pixel)."""
    return io.BytesIO(
        b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        b"\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t"
        b"\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a"
        b"\x1f\x1e\x1d\x1a\x1c\x1c $.\' \",#\x1c\x1c(7),01444\x1f\'9=82<.342\x1e"
        b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f"
        b"\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00"
        b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda\x00\x08\x01\x01"
        b"\x00\x00?\x00\xf5\x0f\xff\xd9"
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def platform(db):
    return Platform.objects.create(name="Test Market", slug="test-market")


@pytest.fixture
def model_version(db):
    return ModelVersion.objects.create(
        name="v1.0.0-resnet50-clip-vit-b32",
        risk_weights={
            "description_verification": 0.30, "image_similarity": 0.20,
            "product_identification": 0.15, "seller_behaviour": 0.15,
            "forensics": 0.10, "shared_intelligence": 0.10,
        },
        thresholds={"tau_phash": 10},
        is_active=True,
    )


@pytest.fixture
def platform_key(db, platform):
    raw_key, hashed = generate_api_key()
    raw_ws, encrypted = generate_webhook_secret()
    PlatformCredential.objects.create(
        platform=platform,
        key_prefix=raw_key[:13],
        hashed_key=hashed,
        encrypted_webhook_secret=encrypted,
        webhook_secret_prefix=raw_ws[:12],
    )
    return raw_key


@pytest.fixture
def api(platform_key):
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=platform_key)
    return client


@pytest.fixture
def admin_api(db):
    user = CustomUser.objects.create_superuser(
        email="admin@test.com", username="admin", password="Admin!99"
    )
    client = APIClient()
    resp = client.post("/api/v1/auth/token/", {"email": "admin@test.com", "password": "Admin!99"})
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
    return client


# ---------------------------------------------------------------------------
# Day 8: Storage service unit tests (mocked)
# ---------------------------------------------------------------------------

def test_upload_image_returns_object_key():
    """upload_image must return a path that never includes the original filename."""
    from marketplace.services.storage_service import upload_image

    with patch("marketplace.services.storage_service._s3_client") as mock_s3:
        mock_client = MagicMock()
        mock_s3.return_value = mock_client
        key = upload_image(_small_jpeg(), "listing-uuid-001", sort_order=0)

    assert key.startswith("images/listing-uuid-001/0_")
    assert key.endswith(".jpg")
    # Original filename must NOT appear.
    assert "small_jpeg" not in key
    assert "unnamed" not in key


def test_presigned_url_format():
    """generate_presigned_url must return a URL string."""
    from marketplace.services.storage_service import generate_presigned_url

    with patch("marketplace.services.storage_service.boto3.client") as mock_boto:
        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = "https://store/key?sig=abc"
        mock_boto.return_value = mock_client
        url = generate_presigned_url("images/test/key.jpg")

    assert url == "https://store/key?sig=abc"


# ---------------------------------------------------------------------------
# Day 9: Listing submission
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_submit_listing_returns_202(api, model_version):
    """POST /api/v1/listings/ returns 202 Accepted with job_id."""
    img = _small_jpeg()
    img.name = "photo.jpg"

    with patch("marketplace.services.storage_service.upload_image", return_value="images/x/0_uuid.jpg"), \
         patch("fraud_engine.tasks.run_analysis_task.apply_async"):
        resp = api.post(
            "/api/v1/listings/",
            data={
                "external_id": "prod_001",
                "seller_account_ref": "seller_a",
                "title": "Samsung Galaxy S23",
                "price": "85000.00",
                "currency": "KES",
                "category": "Smartphones",
                "images": img,
            },
            format="multipart",
        )

    assert resp.status_code == status.HTTP_202_ACCEPTED
    data = resp.json()
    assert "job_id" in data
    assert "listing_id" in data
    assert data["status"] == "QUEUED"
    assert "/api/v1/jobs/" in data["poll_url"]


@pytest.mark.django_db
def test_submit_listing_unauthenticated(db):
    """No API key → 401."""
    client = APIClient()
    resp = client.post("/api/v1/listings/", data={"title": "x"}, format="multipart")
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_submit_listing_missing_required_fields(api, model_version):
    """Missing required fields → 400."""
    with patch("marketplace.services.storage_service.upload_image"), \
         patch("fraud_engine.tasks.run_analysis_task.apply_async"):
        resp = api.post("/api/v1/listings/", data={"external_id": "x"}, format="multipart")
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_submit_duplicate_external_id_returns_409(api, model_version, platform):
    """Submitting duplicate external_id while job is active returns 409 with existing IDs."""
    # First submission.
    img = _small_jpeg()
    img.name = "p.jpg"

    with patch("marketplace.services.storage_service.upload_image", return_value="images/x/0.jpg"), \
         patch("fraud_engine.tasks.run_analysis_task.apply_async"):
        api.post(
            "/api/v1/listings/",
            data={"external_id": "dup_001", "seller_account_ref": "s1",
                  "title": "Phone", "price": "1000", "currency": "KES",
                  "category": "X", "images": img},
            format="multipart",
        )

    # Second submission with same external_id.
    img2 = _small_jpeg()
    img2.name = "p2.jpg"
    with patch("marketplace.services.storage_service.upload_image", return_value="images/x/0.jpg"), \
         patch("fraud_engine.tasks.run_analysis_task.apply_async"):
        resp = api.post(
            "/api/v1/listings/",
            data={"external_id": "dup_001", "seller_account_ref": "s1",
                  "title": "Phone", "price": "1000", "currency": "KES",
                  "category": "X", "images": img2},
            format="multipart",
        )

    assert resp.status_code == status.HTTP_409_CONFLICT
    assert "existing_job_id" in resp.json()


@pytest.mark.django_db
def test_job_created_with_queued_status(api, model_version):
    """AnalysisJob is created with status=QUEUED after submission."""
    img = _small_jpeg()
    img.name = "p.jpg"

    with patch("marketplace.services.storage_service.upload_image", return_value="images/x/0.jpg"), \
         patch("fraud_engine.tasks.run_analysis_task.apply_async"):
        resp = api.post(
            "/api/v1/listings/",
            data={"external_id": "new_001", "seller_account_ref": "s2",
                  "title": "Laptop", "price": "50000", "currency": "KES",
                  "category": "Electronics", "images": img},
            format="multipart",
        )

    job_id = resp.json()["job_id"]
    job = AnalysisJob.objects.get(id=job_id)
    assert job.status == AnalysisJob.STATUS_QUEUED


# ---------------------------------------------------------------------------
# Day 9: Job status polling
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_poll_job_status(api, model_version, platform):
    """GET /api/v1/jobs/{id}/ returns job status."""
    # Create a job directly.
    from marketplace.models import Seller, Listing

    seller = Seller.objects.create(platform=platform, account_ref="s3")
    listing = Listing.objects.create(
        seller=seller, external_id="poll_001", title="Watch",
        price="500", currency="KES", category="Accessories"
    )
    job = AnalysisJob.objects.create(listing=listing, model_version=model_version)

    resp = api.get(f"/api/v1/jobs/{job.id}/")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["id"] == str(job.id)
    assert data["status"] == AnalysisJob.STATUS_QUEUED


@pytest.mark.django_db
def test_poll_job_other_platform_returns_404(db, model_version):
    """Platform B cannot poll Platform A's job."""
    # Platform A job.
    platform_a = Platform.objects.create(name="A", slug="a")
    seller_a = Seller.objects.create(platform=platform_a, account_ref="s1")
    listing_a = Listing.objects.create(
        seller=seller_a, external_id="p001", title="Phone",
        price="100", currency="KES", category="X"
    )
    job_a = AnalysisJob.objects.create(listing=listing_a, model_version=model_version)

    # Platform B credentials.
    platform_b = Platform.objects.create(name="B", slug="b")
    raw_key_b, hashed_b = generate_api_key()
    raw_ws, enc = generate_webhook_secret()
    PlatformCredential.objects.create(
        platform=platform_b, key_prefix=raw_key_b[:13],
        hashed_key=hashed_b, encrypted_webhook_secret=enc,
        webhook_secret_prefix=raw_ws[:12],
    )
    client_b = APIClient()
    client_b.credentials(HTTP_X_API_KEY=raw_key_b)

    resp = client_b.get(f"/api/v1/jobs/{job_a.id}/")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_celery_task_sets_completed(db, model_version, platform):
    """run_analysis_task (scaffold) transitions job to COMPLETED."""
    from marketplace.models import Seller, Listing

    seller = Seller.objects.create(platform=platform, account_ref="celery_s")
    listing = Listing.objects.create(
        seller=seller, external_id="cel_001", title="Table",
        price="10000", currency="KES", category="Furniture"
    )
    job = AnalysisJob.objects.create(listing=listing, model_version=model_version)

    from fraud_engine.tasks import run_analysis_task
    run_analysis_task.apply(args=[str(job.id)])

    job.refresh_from_db()
    assert job.status == AnalysisJob.STATUS_COMPLETED
    assert job.completed_at is not None
