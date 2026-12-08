"""Management command: activate a named ModelVersion.

Usage:
  python manage.py activate_model_version v1.0.0-resnet50-clip-vit-b32

Ensures exactly one ModelVersion has is_active=True.
All others are set to is_active=False in a single transaction.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = "Activate a ModelVersion by name, deactivating all others."

    def add_arguments(self, parser):
        parser.add_argument("name", type=str, help="ModelVersion.name to activate")

    def handle(self, *args, **options):
        from jobs.models import ModelVersion

        name = options["name"]
        try:
            target = ModelVersion.objects.get(name=name)
        except ModelVersion.DoesNotExist:
            raise CommandError(
                f"ModelVersion '{name}' does not exist. "
                f"Available: {list(ModelVersion.objects.values_list('name', flat=True))}"
            )

        with transaction.atomic():
            # Deactivate all first, then activate the target.
            ModelVersion.objects.exclude(pk=target.pk).update(is_active=False)
            target.is_active = True
            target.save(update_fields=["is_active"])

        self.stdout.write(self.style.SUCCESS(f"Activated model version: {name}"))
        self.stdout.write(
            f"  Total active after operation: "
            f"{ModelVersion.objects.filter(is_active=True).count()}"
        )
