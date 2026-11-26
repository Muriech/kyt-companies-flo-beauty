import json

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from apps.core.models import BusinessSettings
from apps.core.utils import client_ip, hit_limit
from apps.dashboard.access import staff_required

from .services import AIUnavailable, admin_reply, customer_reply


def _payload(request):
    try:
        data = json.loads(request.body.decode())
    except ValueError:
        return None, None
    msg = str(data.get("message", "")).strip()
    hist = data.get("history", [])
    return (msg, hist if isinstance(hist, list) else []) if msg else (None, None)


@require_POST
def ask(request):
    if not BusinessSettings.load().ai_enabled:
        return JsonResponse({"error": "The assistant is switched off."}, status=503)
    if hit_limit("ai", client_ip(request) or "?", 12, 300):
        return JsonResponse({"error": "You are asking too fast. Please wait a moment."}, status=429)
    msg, hist = _payload(request)
    if not msg:
        return JsonResponse({"error": "Type a question first."}, status=400)
    try:
        return JsonResponse({"reply": customer_reply(request.user, msg, hist)})
    except AIUnavailable as e:
        return JsonResponse({"error": str(e)}, status=503)


@require_POST
@staff_required("ai.admin")
def admin_ask(request):
    if hit_limit("ai-admin", str(request.user.pk), 30, 300):
        return JsonResponse({"error": "Too many questions. Please wait."}, status=429)
    msg, hist = _payload(request)
    if not msg:
        return JsonResponse({"error": "Type a question first."}, status=400)
    try:
        return JsonResponse({"reply": admin_reply(request.user, msg, hist)})
    except AIUnavailable as e:
        return JsonResponse({"error": str(e)}, status=503)
