import os
import django

os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.development"
django.setup()

from django.conf import settings

print("DB engine:", settings.DATABASES["default"]["ENGINE"])
print("DB name:", settings.DATABASES["default"]["NAME"])
print("DEFAULT_AUTO_FIELD:", settings.DEFAULT_AUTO_FIELD)
print("Queues:", sorted(settings.CELERY_TASK_QUEUES.keys()))
print("acks_late:", settings.CELERY_TASK_ACKS_LATE)
print("rotate:", settings.SIMPLE_JWT["ROTATE_REFRESH_TOKENS"])
print("apps:", len(settings.INSTALLED_APPS))
