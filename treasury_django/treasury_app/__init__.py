# Expose the Celery app so `@shared_task` autodiscovery picks up tasks.
# Wrapped in try/except so any management command that doesn't need celery
# (e.g. `migrate` on a fresh box before deps are installed) still runs.
try:
    from .celery import app as celery_app
    __all__ = ('celery_app',)
except ImportError:
    pass
