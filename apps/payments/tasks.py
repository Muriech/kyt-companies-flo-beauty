from celery import shared_task

from .services import reconcile_pending


@shared_task
def reconcile_pending_task():
    return reconcile_pending()
