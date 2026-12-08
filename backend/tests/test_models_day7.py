"""Day 7 acceptance tests — AnalysisJob, ModelVersion, FaissIndexState, purge task.

Run:  docker compose exec django pytest tests/test_models_day7.py -v
"""
import uuid
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone

from jobs.models import AnalysisJob, FaissIndexState, ModelVersion, FAISS_STATE_SENTINEL_UUID


# ---------------------------------------------------------------------------
# ModelVersion tests
# ---------------------------------------------------------------------------

@pytest.fixture
def model_version(db):
    return ModelVersion.objects.create(
        name="v1.0.0-resnet50-clip-vit-b32",
        risk_weights={
            "description_verification": 0.30,
            "image_similarity": 0.20,
            "product_identification": 0.15,
            "seller_behaviour": 0.15,
            "forensics": 0.10,
            "shared_intelligence": 0.10,
        },
        thresholds={"tau_phash": 10, "tau_intel": 10, "theta_lo": 0.80},
        is_active=True,
    )


@pytest.mark.django_db
def test_model_version_uuid_pk(model_version):
    assert isinstance(model_version.id, uuid.UUID)


@pytest.mark.django_db
def test_model_version_risk_weights_sum(model_version):
    """Weights must sum to 1.00."""
    total = sum(model_version.risk_weights.values())
    assert abs(total - 1.0) < 1e-9


@pytest.mark.django_db
def test_activate_model_version_command(db, model_version):
    """activate_model_version sets exactly one record active."""
    v2 = ModelVersion.objects.create(
        name="v2.0.0-test",
        risk_weights={
            "description_verification": 0.30,
            "image_similarity": 0.20,
            "product_identification": 0.15,
            "seller_behaviour": 0.15,
            "forensics": 0.10,
            "shared_intelligence": 0.10,
        },
        thresholds={},
        is_active=False,
    )
    from django.core.management import call_command
    call_command("activate_model_version", "v2.0.0-test")
    model_version.refresh_from_db()
    v2.refresh_from_db()
    assert v2.is_active is True
    assert model_version.is_active is False
    assert ModelVersion.objects.filter(is_active=True).count() == 1


# ---------------------------------------------------------------------------
# AnalysisJob tests
# ---------------------------------------------------------------------------

@pytest.fixture
def platform_and_seller(db):
    from platforms.models import Platform
    from marketplace.models import Seller
    p = Platform.objects.create(name="Market1", slug="market1")
    s = Seller.objects.create(platform=p, account_ref="s1")
    return p, s


@pytest.fixture
def listing(db, platform_and_seller):
    from marketplace.models import Listing
    _, s = platform_and_seller
    return Listing.objects.create(
        seller=s, external_id="p001", title="Phone",
        price="1000", currency="KES", category="Electronics"
    )


@pytest.fixture
def job(db, listing, model_version):
    return AnalysisJob.objects.create(listing=listing, model_version=model_version)


@pytest.mark.django_db
def test_analysis_job_uuid_pk(job):
    assert isinstance(job.id, uuid.UUID)


@pytest.mark.django_db
def test_analysis_job_default_queued(job):
    assert job.status == AnalysisJob.STATUS_QUEUED


@pytest.mark.django_db
def test_run_analysis_task_idempotent(db, job):
    """A completed job must not be re-processed on re-delivery."""
    job.status = AnalysisJob.STATUS_COMPLETED
    job.save()

    from fraud_engine.tasks import run_analysis_task
    run_analysis_task(str(job.id))  # call directly (no worker)

    job.refresh_from_db()
    assert job.status == AnalysisJob.STATUS_COMPLETED
    # started_at should NOT have been set (task returned early).
    assert job.started_at is None


@pytest.mark.django_db
def test_run_analysis_task_sets_processing_then_completed(db, job):
    """run_analysis_task (scaffold) transitions QUEUED → COMPLETED."""
    from fraud_engine.tasks import run_analysis_task

    run_analysis_task.apply(args=[str(job.id)])
    job.refresh_from_db()
    assert job.status == AnalysisJob.STATUS_COMPLETED
    assert job.completed_at is not None


# ---------------------------------------------------------------------------
# FaissIndexState tests
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_faiss_index_state_seeded(db):
    """After data migration, exactly one FaissIndexState row exists."""
    # The seed migration creates one row; test that it can be fetched.
    state, created = FaissIndexState.objects.get_or_create(
        id=FAISS_STATE_SENTINEL_UUID,
        defaults={"dimension": 2048},
    )
    assert state.dimension == 2048
    assert FaissIndexState.objects.count() == 1


# ---------------------------------------------------------------------------
# purge_expired_images task tests
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_purge_expired_images_deletes_expired(db, listing):
    """purge_expired_images deletes images whose expires_at has passed."""
    from marketplace.models import ListingImage
    from datetime import timedelta

    # Create an image with expires_at in the past.
    img = ListingImage.objects.create(
        listing=listing,
        object_key="images/test/expired.jpg",
        sort_order=0,
    )
    img.expires_at = timezone.now() - timedelta(seconds=1)
    img.save(update_fields=["expires_at"])

    with patch("django.core.files.storage.default_storage.exists", return_value=True), \
         patch("django.core.files.storage.default_storage.delete") as mock_del:
        from fraud_engine.tasks import purge_expired_images
        result = purge_expired_images()

    mock_del.assert_called_once_with("images/test/expired.jpg")
    img.refresh_from_db()
    assert img.storage_deleted_at is not None
    assert img.deletion_verified is True
    assert result["deleted"] == 1


@pytest.mark.django_db
def test_purge_expired_images_skips_unexpired(db, listing):
    """Images within retention window must not be deleted."""
    from marketplace.models import ListingImage

    img = ListingImage.objects.create(
        listing=listing,
        object_key="images/test/fresh.jpg",
        sort_order=0,
    )
    # expires_at is ~1 year in the future (set in ListingImage.save()).

    with patch("django.core.files.storage.default_storage.delete") as mock_del:
        from fraud_engine.tasks import purge_expired_images
        result = purge_expired_images()

    mock_del.assert_not_called()
    img.refresh_from_db()
    assert img.storage_deleted_at is None
    assert result["deleted"] == 0


@pytest.mark.django_db
def test_purge_failed_count_increments(db, listing):
    """Failed deletions increment deletion_failed_count."""
    from marketplace.models import ListingImage
    from datetime import timedelta

    img = ListingImage.objects.create(
        listing=listing,
        object_key="images/test/fail.jpg",
        sort_order=0,
    )
    img.expires_at = timezone.now() - timedelta(seconds=1)
    img.save(update_fields=["expires_at"])

    with patch("django.core.files.storage.default_storage.exists", return_value=True), \
         patch("django.core.files.storage.default_storage.delete", side_effect=Exception("S3 error")):
        from fraud_engine.tasks import purge_expired_images
        result = purge_expired_images()

    img.refresh_from_db()
    assert img.deletion_failed_count == 1
    assert img.storage_deleted_at is None
    assert result["failed"] == 1
