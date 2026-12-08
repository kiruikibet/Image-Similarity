"""CustomUser model (docs/database-schema.md §3.3, docs/api-specification.md §2.1).

Extends AbstractBaseUser + PermissionsMixin so that Django's full permission
system (has_perm, groups, user_permissions) works out of the box.
UUID primary key via the shared UUIDModel base.
"""

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models

from common.models import UUIDModel
from .managers import CustomUserManager


class CustomUser(UUIDModel, AbstractBaseUser, PermissionsMixin):
    """
    Application user (moderators and admins only — sellers never log in here).

    Role values:
        ADMIN     — full system access; passes IsAdmin checks
        MODERATOR — reviews flagged listings on assigned platforms
        ANALYST   — read-only analyst access (reserved for future use)
    """

    ROLE_ADMIN = "ADMIN"
    ROLE_MODERATOR = "MODERATOR"
    ROLE_ANALYST = "ANALYST"

    ROLE_CHOICES = [
        (ROLE_ADMIN, "Admin"),
        (ROLE_MODERATOR, "Moderator"),
        (ROLE_ANALYST, "Analyst"),
    ]

    email = models.EmailField(unique=True)
    username = models.CharField(max_length=150, unique=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_MODERATOR)

    is_active = models.BooleanField(default=True)
    # is_staff gates Django admin only — never used as an API auth signal.
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(auto_now_add=True)

    # is_superuser, groups, user_permissions come from PermissionsMixin.

    USERNAME_FIELD = "email"           # login by email
    REQUIRED_FIELDS = ["username"]     # prompted by createsuperuser

    objects = CustomUserManager()

    class Meta:
        db_table = "accounts_customuser"
        verbose_name = "user"
        verbose_name_plural = "users"
        indexes = [
            models.Index(fields=["role"]),
        ]

    def __str__(self):
        return f"{self.email} ({self.role})"

    @property
    def is_admin(self):
        """True when the user passes the IsAdmin DRF permission check."""
        return self.is_superuser or self.role == self.ROLE_ADMIN
