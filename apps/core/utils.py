import re
from functools import wraps

from django.core.cache import cache
from django.http import HttpResponse

from .models import AuditLog

_PHONE_DIGITS = re.compile(r"\D")


def normalize_phone(raw: str) -> str:
    """Return +254XXXXXXXXX for 07.., 01.., 7.., 254.., +254.. Kenyan numbers, or '' if invalid."""
    if not raw:
        return ""
    s = raw.strip()
    digits = _PHONE_DIGITS.sub("", s)
    if digits.startswith("254") and len(digits) == 12:
        national = digits[3:]
    elif digits.startswith("0") and len(digits) == 10:
        national = digits[1:]
    elif len(digits) == 9:
        national = digits
    else:
        return ""
    if national[0] not in "71" or not national.isdigit():
        return ""
    return "+254" + national


def client_ip(request):
    if request is None:
        return None

    import ipaddress
    from django.conf import settings

    remote_addr = request.META.get("REMOTE_ADDR", "").strip()
    if not remote_addr:
        return None

    try:
        remote_ip = ipaddress.ip_address(remote_addr)
    except ValueError:
        return remote_addr

    trusted_proxies = []
    for entry in getattr(settings, "TRUSTED_PROXY_IPS", []):
        try:
            trusted_proxies.append(ipaddress.ip_network(entry, strict=False))
        except ValueError:
            continue

    if not any(remote_ip in network for network in trusted_proxies):
        return remote_addr

    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if not forwarded:
        return remote_addr

    try:
        client_address = forwarded.split(",")[0].strip()
        return str(ipaddress.ip_address(client_address))
    except ValueError:
        return remote_addr


def audit(request, action, obj=None, user=None, **metadata):
    """Write an audit record. `request` may be None (background jobs)."""
    actor = user or (getattr(request, "user", None) if request is not None else None)
    if actor is not None and not getattr(actor, "is_authenticated", False):
        actor = None
    AuditLog.objects.create(
        user=actor, user_label=(actor.email if actor else metadata.pop("who", "")),
        action=action,
        object_type=obj.__class__.__name__ if obj is not None else "",
        object_id=str(getattr(obj, "pk", "")) if obj is not None else "",
        object_label=str(obj)[:200] if obj is not None else "",
        ip_address=client_ip(request), metadata={k: str(v) for k, v in metadata.items()},
    )


def hit_limit(scope: str, ident: str, limit: int, window: int) -> bool:
    """True if this identifier has exceeded `limit` hits in `window` seconds."""
    key = f"rl:{scope}:{ident}"
    if cache.add(key, 1, window):
        return False
    try:
        return cache.incr(key) > limit
    except ValueError:
        cache.set(key, 1, window)
        return False


def ratelimit(scope, limit=10, window=60, methods=("POST",)):
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method in methods and hit_limit(scope, client_ip(request) or "?", limit, window):
                return HttpResponse("Too many attempts. Please wait a minute and try again.", status=429)
            return view(request, *args, **kwargs)
        return wrapper
    return deco


def money(value):
    return f"KES {value:,.2f}"
