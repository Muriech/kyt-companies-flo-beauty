"""Notifications: in-app + email. Email is sent in the background (Celery) when Redis is configured."""
import logging

from django.conf import settings
from django.core.mail import send_mail

from .models import Notification

log = logging.getLogger(__name__)


def send_email(to, subject, body):
    if not to:
        return
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [to], fail_silently=False)
    except Exception:  # never break an order because email failed
        log.exception("Email to %s failed", to)


def notify(user=None, title="", message="", link="", email=None):
    """Create an in-app notification (if user) and queue an email (if address)."""
    from .tasks import send_email_task
    if user is not None:
        Notification.objects.create(user=user, title=title, message=message, link=link)
        if email is None:
            email = user.email
    if email:
        send_email_task.delay(email, title, message or title)
