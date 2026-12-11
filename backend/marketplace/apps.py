from django.apps import AppConfig


class MarketplaceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "marketplace"

    def ready(self):
        """Ensure the media bucket exists when Django starts.

        Runs in the Django container and all Celery workers.
        Silently skips if the object store is unreachable (e.g. during
        `manage.py check` without the store running).
        """
        try:
            from marketplace.services.storage_service import ensure_bucket_exists
            ensure_bucket_exists()
        except Exception:
            # Do not crash the entire Django startup if the object store is
            # temporarily unavailable. The first real upload will fail visibly.
            pass
