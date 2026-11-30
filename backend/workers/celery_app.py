"""
Celery application configuration.
"""
from celery import Celery

from config import get_settings

settings = get_settings()

celery_app = Celery(
    "tempmail",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "workers.domain_health_worker",
        "workers.email_processor",
        "workers.expiry_worker",
        "workers.webhook_worker",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,          # Only ack after task completes (at-least-once delivery)
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1, # Fair dispatch
    task_soft_time_limit=120,     # 2 min soft limit
    task_time_limit=180,          # 3 min hard limit
    # Celery Beat schedule
    beat_schedule={
        "expiry-cleanup-every-minute": {
            "task": "workers.expiry_worker.cleanup_expired_inboxes",
            "schedule": 60.0,  # Every 60 seconds
        },
        "domain-dns-health-check-hourly": {
            "task": "workers.domain_health_worker.check_all_domains_health",
            "schedule": 3600.0,  # Every 1 hour
        },
    },
)
