from celery import Celery
from sqlalchemy import select

from .config import get_settings
from .database import SessionLocal
from .models import TrainingJob
from .services import poll_training_job, submit_training_job

settings = get_settings()
celery = Celery("loopforge", broker=settings.redis_url, backend=settings.redis_url)
celery.conf.task_always_eager = settings.celery_always_eager
celery.conf.beat_schedule = {
    "poll-active-training-jobs": {
        "task": "loopforge.poll_active_jobs",
        "schedule": 60.0,
    }
}


@celery.task(name="loopforge.submit_training_job")
def submit_training_job_task(job_id: str) -> None:
    with SessionLocal() as session:
        submit_training_job(session, job_id)


@celery.task(name="loopforge.poll_active_jobs")
def poll_active_jobs_task() -> None:
    with SessionLocal() as session:
        ids = session.scalars(
            select(TrainingJob.id).where(TrainingJob.status.in_(["queued", "training"]))
        ).all()
        for job_id in ids:
            poll_training_job(session, job_id)
