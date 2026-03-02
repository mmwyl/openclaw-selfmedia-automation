"""Celery 应用配置与定时任务注册"""
from celery import Celery
from celery.schedules import crontab
from app.core.config import settings

celery_app = Celery(
    "selfmedia",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.tasks.publish_tasks",
        "app.tasks.report_tasks",
        "app.tasks.crawl_tasks",
        "app.tasks.alert_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)

celery_app.conf.beat_schedule = {
    # 每周一 09:00 推送周报
    "weekly-report": {
        "task": "app.tasks.report_tasks.send_weekly_report",
        "schedule": crontab(hour=9, minute=0, day_of_week=1),
    },
    # 每天 08:30 检查数据异常
    "daily-alert-check": {
        "task": "app.tasks.alert_tasks.check_data_anomaly",
        "schedule": crontab(hour=8, minute=30),
    },
    # 每 5 分钟检查待发布任务
    "check-scheduled-publish": {
        "task": "app.tasks.publish_tasks.execute_scheduled_tasks",
        "schedule": crontab(minute="*/5"),
    },
}
