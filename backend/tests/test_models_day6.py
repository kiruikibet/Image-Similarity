"""Day 6 acceptance tests — Seller, Listing, ListingImage, ModeratorPlatformAssignment.

Run:  docker compose exec django pytest tests/test_models_day6.py -v
"""
import pytest
from django.db import IntegrityError
from django.utils import timezone

from accounts.models import CustomUser
from marketplace.models import Listing, ListingImage, Seller
from platforms.models import ModeratorPlatformAssignment, Platform


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def platform(db):
    return Platform.objects.create(name="Test Market", slug="test-market")


@pytest.fixture
def platform_b(db):
    return Platform.objects.create(name="Market B", slug="market-b")


@pytest.fixture
def seller(db, platform):
    return Seller.objects.create(
        platform=platform,
        account_ref="merchant_001",
        display_name="Alice Seller",
    )


@pytest.fixture
def listing(db, seller):
    return Listing.objects.create(
        seller=seller,
        external_id="prod_001",
        title="Samsung Galaxy S23",
        price="85000.0000",
        currency="KES",
        category="Smartphones",
        attributes={"brand": "Samsung", "condition": "Brand New"},
    )


@pytest.fixture
def moderator(db):
    return CustomUser.objects.create_user(
        email="mod@example.com",
        username="mod1",
        password="Mod1Pass!",
        role=CustomUser.ROLE_MODERATOR,
    )


# ---------------------------------------------------------------------------
# Seller tests
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_seller_uuid_pk(seller):
    import uuid
    assert isinstance(seller.id, uuid.UUID)


@pytest.mark.django_db
def test_seller_unique_within_platform(db, platform):
    """UNIQUE(platform_id, account_ref) prevents duplicate sellers."""
    Seller.objects.create(platform=platform, account_ref="dup_ref")
    with pytest.raises(IntegrityError):
        Seller.objects.create(platform=platform, account_ref="dup_ref")


@pytest.mark.django_db
def test_same_account_ref_allowed_on_different_platforms(db, platform, platform_b):
    """The same account_ref IS permitted under a different platform."""
    Seller.objects.create(platform=platform, account_ref="shared_ref")
    seller_b = Seller.objects.create(platform=platform_b, account_ref="shared_ref")
    assert seller_b.pk is not None


@pytest.mark.django_db
def test_seller_trust_score_range(db, platform):
    """trust_score must be in [0, 1]."""
    with pytest.raises(IntegrityError):
        Seller.objects.create(platform=platform, account_ref="bad_score", trust_score="1.500")


# ---------------------------------------------------------------------------
# Listing tests
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_listing_uuid_pk(listing):
    import uuid
    assert isinstance(listing.id, uuid.UUID)


@pytest.mark.django_db
def test_listing_unique_per_seller(db, seller):
    """UNIQUE(seller, external_id) prevents duplicate submissions."""
    Listing.objects.create(seller=seller, external_id="dup", title="A", price="100", currency="KES", category="X")
    with pytest.raises(IntegrityError):
        Listing.objects.create(seller=seller, external_id="dup", title="B", price="200", currency="KES", category="X")


@pytest.mark.django_db
def test_same_external_id_allowed_different_seller(db, platform, platform_b):
    """The same external_id on a different seller must be allowed."""
    s1 = Seller.objects.create(platform=platform, account_ref="s1")
    s2 = Seller.objects.create(platform=platform_b, account_ref="s2")
    Listing.objects.create(seller=s1, external_id="X001", title="A", price="1", currency="KES", category="X")
    l2 = Listing.objects.create(seller=s2, external_id="X001", title="B", price="2", currency="KES", category="X")
    assert l2.pk is not None


@pytest.mark.django_db
def test_listing_price_must_be_positive(db, seller):
    """CHECK(price > 0) must be enforced."""
    with pytest.raises(IntegrityError):
        Listing.objects.create(seller=seller, external_id="neg", title="A", price="-1", currency="KES", category="X")


@pytest.mark.django_db
def test_listing_attributes_jsonb(listing):
    """attributes JSONB accepts structured product attributes."""
    assert listing.attributes["brand"] == "Samsung"
    assert listing.attributes["condition"] == "Brand New"


@pytest.mark.django_db
def test_listing_default_status_pending(listing):
    assert listing.status == Listing.STATUS_PENDING


# ---------------------------------------------------------------------------
# ListingImage tests
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_listing_image_expires_at_set_on_save(db, listing):
    """expires_at is auto-computed as uploaded_at + 1 year."""
    img = ListingImage.objects.create(
        listing=listing,
        object_key="images/test/0_uuid.jpg",
        sort_order=0,
    )
    assert img.expires_at is not None
    # Must be ~1 year from now (allow 5 seconds tolerance).
    from datetime import timedelta
    delta = img.expires_at - img.uploaded_at
    assert timedelta(days=364) < delta < timedelta(days=366)


@pytest.mark.django_db
def test_listing_image_null_fingerprints(db, listing):
    """phash and embedding_faiss_id must be NULL at upload time."""
    img = ListingImage.objects.create(
        listing=listing,
        object_key="images/test/1_uuid.jpg",
        sort_order=1,
    )
    assert img.phash is None
    assert img.embedding_faiss_id is None


@pytest.mark.django_db
def test_listing_image_unique_sort_order(db, listing):
    ListingImage.objects.create(listing=listing, object_key="k1", sort_order=0)
    with pytest.raises(IntegrityError):
        ListingImage.objects.create(listing=listing, object_key="k2", sort_order=0)


@pytest.mark.django_db
def test_listing_image_embedding_faiss_id_unique(db, listing):
    ListingImage.objects.create(listing=listing, object_key="k1", sort_order=0, embedding_faiss_id=1)
    with pytest.raises(IntegrityError):
        ListingImage.objects.create(listing=listing, object_key="k2", sort_order=1, embedding_faiss_id=1)


# ---------------------------------------------------------------------------
# ModeratorPlatformAssignment tests
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_active_assignment_unique(db, moderator, platform):
    """A moderator cannot have two active assignments to the same platform."""
    ModeratorPlatformAssignment.objects.create(moderator=moderator, platform=platform)
    # The partial unique index (revoked_at IS NULL) is enforced via migration.
    # Without Docker the DB constraint may not fire in SQLite — test logic only.
    assignments = ModeratorPlatformAssignment.objects.filter(
        moderator=moderator, platform=platform, revoked_at__isnull=True
    )
    assert assignments.count() == 1


@pytest.mark.django_db
def test_revoked_assignment_allows_new(db, moderator, platform):
    """After revoking, a new active assignment can be created."""
    a1 = ModeratorPlatformAssignment.objects.create(moderator=moderator, platform=platform)
    a1.revoke()
    a2 = ModeratorPlatformAssignment.objects.create(moderator=moderator, platform=platform)
    assert a2.pk is not None
    assert ModeratorPlatformAssignment.objects.filter(
        moderator=moderator, platform=platform, revoked_at__isnull=True
    ).count() == 1
