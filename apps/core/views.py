
from django.http import Http404
from django.shortcuts import get_object_or_404, render, redirect

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import validate_email
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Article, ContentPage, Subscriber
from .utils import ratelimit


def page(request, slug):
    """
    Display website information pages.

    The About Us page uses its dedicated rich-content layout.
    FAQs, policies and other pages retain their normal paragraph layout.
    """

    obj = get_object_or_404(ContentPage, slug=slug)

    # All editable sections of the About Us page
    about_sections = [
        obj.introduction,
        obj.who_we_are,
        obj.our_story,
        obj.mission,
        obj.vision,
        obj.why_choose_us,
        obj.core_values,
        obj.beauty_philosophy,
        obj.closing_message,
    ]

    # Check whether the About Us page contains rich content
    has_about_content = (
        slug == "about"
        and any(
            section.strip()
            for section in about_sections
            if section
        )
    )

    # Preserve the existing paragraph-based content
    paragraphs = [
        paragraph
        for paragraph in obj.body.split("\n\n")
        if paragraph.strip()
    ]

    return render(
        request,
        "site/page.html",
        {
            "page": obj,
            "paragraphs": paragraphs,
            "has_about_content": has_about_content,
        },
    )


def contact(request):
    return render(request, "site/contact.html")


def forbidden(request, exception=None):
    return render(request, "403.html", status=403)


def health(request):
    from django.db import connection
    from django.http import JsonResponse

    with connection.cursor() as c:
        c.execute("SELECT 1")

    return JsonResponse({"status": "ok"})


def blog(request):
    qs = Article.objects.filter(
        is_published=True,
        published_at__lte=timezone.now(),
    )

    return render(
        request,
        "site/blog.html",
        {
            "page": Paginator(qs, 9).get_page(
                request.GET.get("page")
            )
        },
    )


def article(request, slug):
    a = get_object_or_404(
        Article,
        slug=slug,
        is_published=True,
        published_at__lte=timezone.now(),
    )

    return render(
        request,
        "site/article.html",
        {
            "a": a,
            "paragraphs": [
                paragraph
                for paragraph in a.body.split("\n\n")
                if paragraph.strip()
            ],
            "more": Article.objects.filter(
                is_published=True
            ).exclude(pk=a.pk)[:3],
        },
    )


@require_POST
@ratelimit("newsletter", limit=6, window=600)
def newsletter(request):
    email = request.POST.get("email", "").strip().lower()

    try:
        validate_email(email)
    except ValidationError:
        messages.error(
            request,
            "Please enter a valid email address.",
        )
        return redirect(
            request.META.get("HTTP_REFERER") or "/"
        )

    sub, created = Subscriber.objects.get_or_create(
        email=email
    )

    if not created and not sub.is_active:
        sub.is_active = True
        sub.save(update_fields=["is_active"])

    messages.success(
        request,
        "Thank you for subscribing!",
    )

    return redirect("catalog:home")


def unsubscribe(request, token):
    sub = get_object_or_404(
        Subscriber,
        token=token,
    )

    if request.method == "POST":
        sub.is_active = False
        sub.save(update_fields=["is_active"])

        messages.info(
            request,
            "You have been unsubscribed.",
        )

        return redirect("catalog:home")

    return render(
        request,
        "site/unsubscribe.html",
        {
            "sub": sub,
        },
    )
