"""Background tasks executed by Celery.

These run inside the worker, not the web process. The web process only
reads the cache (`get_yield_curve()` falls through to an inline fetch if
the cache is cold - that's the safety net, not the steady state).
"""
import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    name='liquidity.tasks.refresh_yield_curve',
    autoretry_for=(Exception,),
    retry_backoff=30,          # 30s, 60s, 120s, ...
    retry_backoff_max=600,     # cap at 10min
    retry_jitter=True,
    max_retries=5,
)
def refresh_yield_curve(self):
    """Fetch the latest curve from Treasury, populate the cache, and snapshot it.

    Scheduled daily by Celery beat (see treasury_app/celery.py). Also safe
    to invoke ad-hoc from `manage.py shell` or via the admin if you need a
    forced refresh.
    """
    # Late import keeps the worker boot path free of model imports.
    from liquidity.treasury import get_yield_curve

    curve = get_yield_curve(force_refresh=True)
    logger.info(
        'refresh_yield_curve: as_of=%s source=%s tenors=%d',
        curve.get('as_of'), curve.get('source'), len(curve.get('yields', {})),
    )
    return {'as_of': curve.get('as_of'), 'source': curve.get('source')}
