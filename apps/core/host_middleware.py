from django.conf import settings


class SalonSubdomainURLConfMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host().split(":")[0].strip().lower().rstrip(".")
        salon_host = (
            getattr(settings, "FLO_SALON_HOST", "")
            .strip()
            .lower()
            .rstrip(".")
        )

        if salon_host and host == salon_host:
            request.urlconf = "config.salon_urls"

        return self.get_response(request)
