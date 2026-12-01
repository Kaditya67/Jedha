from celery import Celery

from app.core.config import get_app_settings

settings = get_app_settings()

app = Celery("fastapi_template")

app.conf.update(
    broker_url=settings.celery_broker_url,
    result_backend=settings.celery_result_backend,
    result_expires=settings.celery_result_expires,
    task_track_started=settings.celery_task_track_started,
    enable_utc=settings.celery_enable_utc,
    timezone=settings.celery_timezone,
    task_always_eager=settings.celery_task_always_eager,
)

app.autodiscover_tasks()
