from .services import capture_ref


class ReferralMiddleware:
    """Any page visited with ?ref=<ambassador> remembers that ambassador for the rest of the visit."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        ref = request.GET.get("ref")
        if ref and request.method == "GET":
            capture_ref(request, ref.strip().lower()[:60])
        return self.get_response(request)
