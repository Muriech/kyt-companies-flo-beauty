import hashlib

from django.core.cache import cache
from django.utils import timezone

from apps.core.models import ActiveSession
from apps.core.utils import client_ip


HEARTBEAT_INTERVAL_SECONDS = 60


def _session_hash(request):
    """Return a SHA-256 hash of the Django session key."""
    session_key = request.session.session_key

    if not session_key:
        request.session.save()
        session_key = request.session.session_key

    if not session_key:
        return None

    return hashlib.sha256(
        session_key.encode("utf-8")
    ).hexdigest()


def start_activity_session(request, user, workspace):
    """Register a session after successful authentication."""
    if not user or not user.is_authenticated:
        return None

    if workspace not in (
        ActiveSession.Workspace.CUSTOMER,
        ActiveSession.Workspace.KYT,
        ActiveSession.Workspace.SALON,
    ):
        raise ValueError("Invalid activity workspace.")

    session_hash = _session_hash(request)

    if not session_hash:
        return None

    now = timezone.now()

    record, _ = ActiveSession.objects.update_or_create(
        session_key_hash=session_hash,
        defaults={
            "user": user,
            "workspace": workspace,
            "ip_address": client_ip(request),
            "user_agent": request.META.get("HTTP_USER_AGENT", "")[:1000],
            "login_at": now,
            "last_seen": now,
            "expires_at": request.session.get_expiry_date(),
            "logged_out_at": None,
            "is_active": True,
        },
    )

    return record


def touch_activity_session(request):
    """Update last_seen at most once every 60 seconds per session."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return False

    session_hash = _session_hash(request)

    if not session_hash:
        return False

    cache_key = f"activity:heartbeat:{session_hash}"

    if not cache.add(cache_key, 1, HEARTBEAT_INTERVAL_SECONDS):
        return False

    try:
        updated = ActiveSession.objects.filter(
            session_key_hash=session_hash,
            user=request.user,
            is_active=True,
        ).update(last_seen=timezone.now())
    except Exception:
        cache.delete(cache_key)
        raise

    if not updated:
        cache.delete(cache_key)

    return bool(updated)


def end_activity_session(request):
    """Close the existing authenticated session without creating a new key."""
    session_key = request.session.session_key

    if not session_key:
        return False

    session_hash = hashlib.sha256(
        session_key.encode("utf-8")
    ).hexdigest()

    now = timezone.now()

    updated = ActiveSession.objects.filter(
        session_key_hash=session_hash,
        is_active=True,
    ).update(
        is_active=False,
        logged_out_at=now,
        last_seen=now,
    )

    cache.delete(f"activity:heartbeat:{session_hash}")

    return bool(updated)
