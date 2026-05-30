"""Celery application for the treasury liquidity desk.

Started by `celery -A treasury_app worker` and `celery -A treasury_app beat`
(see docker-compose.yml). The beat schedule below pulls the latest yield curve
once on weekdays at 5:15pm ET — Treasury typically publishes by ~4:30pm.
"""
import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'treasury_app.settings')

app = Celery('treasury_app')

# Read CELERY_* settings from Django config.
app.config_from_object('django.conf:settings', namespace='CELERY')

# Auto-discover @shared_task definitions in every installed app.
app.autodiscover_tasks()

# Daily background refresh — runs in the worker, never on a user request.
app.conf.beat_schedule = {
    'refresh-yield-curve-weekdays': {
        'task':     'liquidity.tasks.refresh_yield_curve',
        # Crontab uses CELERY_TIMEZONE (America/New_York) so this is 5:15pm ET.
        'schedule': crontab(hour=17, minute=15, day_of_week='mon-fri'),
    },
}
