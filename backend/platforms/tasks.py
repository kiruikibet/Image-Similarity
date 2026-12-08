"""Platform-related Celery tasks.

retry_failed_webhooks — implemented from Day 29.
dispatch_webhook_task — implemented from Day 29.
"""

import logging
from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(queue="maintenance")
def retry_failed_webhooks():
    """Sweep WebhookDelivery rows due for retry and re-dispatch them.

    Implemented fully on Day 29 (docs/project-plan.md).
    Placeholder registered in Beat schedule so Day 7 starts the Beat container
    without missing-task errors.
    """
    logger.debug("retry_failed_webhooks: placeholder (implemented Day 29)")


@shared_task(queue="ai_processing")
def dispatch_webhook_task(delivery_id: str):
    """Deliver a single WebhookDelivery. Implemented Day 29."""
    logger.debug("dispatch_webhook_task: placeholder for delivery %s", delivery_id)
