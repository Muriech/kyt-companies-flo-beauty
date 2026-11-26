
import time
import secrets
import os

from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.forms import SetPasswordForm
from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.http import JsonResponse, HttpResponseRedirect
from django.utils.http import urlencode
from django.shortcuts import redirect, render, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core.utils import audit

from .access import (
    salon_required,
    salon_super_admin_required,
    kyt_super_admin_required,
    is_authorized_super_admin,
    is_salon_super_admin,
)

from .forms import (
    SalonStaffCreateForm,
    SalonPostForm,
    SalonProfileForm,
    SalonServiceForm,
    HairstyleForm,
    GalleryImageForm,
    PromotionForm,
    SalonCustomerForm,
    CustomerReviewForm,
)

from .models import (
    SalonProfile,
    SalonActivity,
    SalonMembership,
    SalonRole,
    SalonService,
    Hairstyle,
    GalleryImage,
    Promotion,
    CustomerReview,
    SalonPost,
    SalonCustomer,
)

User = get_user_model()


# ============================================================
# FLO SALON DASHBOARD
# ============================================================

@salon_required("salon.dashboard.view")
def dashboard(request):
    salon = request.salon
    today = timezone.localdate()

    activities_today = SalonActivity.objects.filter(
        salon=salon,
        created_at__date=today,
    )

    kyt_admin = is_authorized_super_admin(request.user)
    salon_admin = is_salon_super_admin(request.user, salon)

    context = {
        "salon": salon,
        "membership": request.salon_membership,

        "can_manage_staff": kyt_admin or salon_admin,
        "can_manage_salon_admins": kyt_admin,

        "is_salon_super_admin": salon_admin,
        "is_kyt_super_admin": kyt_admin,

        "service_count": SalonService.objects.filter(
            salon=salon,
            is_active=True,
        ).count(),

        "hairstyle_count": Hairstyle.objects.filter(
            salon=salon,
            is_active=True,
        ).count(),
        "customer_count": SalonCustomer.objects.filter(
            salon=salon,
        ).count(),

        "gallery_count": GalleryImage.objects.filter(
            salon=salon,
            is_active=True,
        ).count(),

        "promotion_count": Promotion.objects.filter(
            salon=salon,
            is_active=True,
        ).count(),

        "pending_reviews": CustomerReview.objects.filter(
            salon=salon,
            status="pending",
        ).count(),

        "staff_count": SalonMembership.objects.filter(
            salon=salon,
            is_active=True,
        ).count(),

        "views_today": activities_today.filter(
            event_type="page_view",
        ).count(),

        "whatsapp_clicks_today": activities_today.filter(
            event_type="whatsapp_click",
        ).count(),

        "phone_clicks_today": activities_today.filter(
            event_type="phone_click",
        ).count(),
    }

    return render(
        request,
        "salon/dashboard.html",
        context,
    )


# ============================================================
# STAFF PASSWORD MANAGEMENT
# ============================================================

@salon_required()
def change_password(request):
    form = SetPasswordForm(
        request.user,
        request.POST or None,
    )

    for field in form.fields.values():
        field.widget.attrs["class"] = "form-control"

    if request.method == "POST" and form.is_valid():
        user = form.save()

        user.must_change_password = False
        user.save(update_fields=["must_change_password"])

        update_session_auth_hash(request, user)

        audit(
            request,
            "salon.staff.password_changed",
            user,
        )

        messages.success(
            request,
            "Your password has been changed.",
        )

        return redirect("salon:dashboard")

    return render(
        request,
        "salon/change_password.html",
        {
            "form": form,
            "salon": request.salon,
        },
    )


# ============================================================
# STAFF SESSION MANAGEMENT
# ============================================================

@salon_required()
def session_status(request):
    from django.conf import settings

    now = time.time()
    session = request.session

    idle_left = settings.STAFF_IDLE_TIMEOUT_SECONDS - (
        now - session.get("staff_last_activity", now)
    )

    absolute_left = settings.STAFF_SESSION_MAX_SECONDS - (
        now - session.get("staff_login_at", now)
    )

    return JsonResponse({
        "seconds_left": int(
            max(min(idle_left, absolute_left), 0)
        ),
        "limited_by_absolute": absolute_left < idle_left,
        "warn_at": settings.STAFF_IDLE_WARNING_SECONDS,
    })


@require_POST
@salon_required()
def session_keepalive(request):
    request.session["staff_last_activity"] = time.time()

    return JsonResponse({
        "ok": True,
    })


# ============================================================
# FLO SALON STAFF DIRECTORY
# KYT SUPER ADMIN OR FLO SALON SUPER ADMIN
# ============================================================

@salon_super_admin_required
def staff_list(request):
    salon = request.salon

    memberships = (
        SalonMembership.objects
        .filter(salon=salon)
        .select_related(
            "user",
            "role",
        )
        .order_by("-id")
    )

    search = request.GET.get("q", "").strip()

    if search:
        memberships = memberships.filter(
            Q(user__full_name__icontains=search)
            | Q(user__email__icontains=search)
            | Q(user__phone__icontains=search)
            | Q(role__name__icontains=search)
        )

    # Only roles belonging to this FLO Salon are displayed.
    salon_roles = SalonRole.objects.filter(
        salon=salon,
    ).order_by("name")

    kyt_admin = is_authorized_super_admin(request.user)
    salon_admin = is_salon_super_admin(request.user, salon)

    context = {
        "salon": salon,
        "memberships": memberships,
        "search": search,

        "salon_roles": salon_roles,

        "total_staff": SalonMembership.objects.filter(
            salon=salon,
        ).count(),

        "active_staff": SalonMembership.objects.filter(
            salon=salon,
            is_active=True,
        ).count(),

        "can_manage_staff": kyt_admin or salon_admin,

        # Appointment and removal controls are KyT-only.
        "can_manage_salon_admins": kyt_admin,

        # Used by the template to protect the primary administrator.
        "primary_admin_email": os.environ.get(
            "FLO_ADMIN_EMAIL", ""
        ).strip().lower(),

        "is_salon_super_admin": salon_admin,
        "is_kyt_super_admin": kyt_admin,
    }

    return render(
        request,
        "salon/staff/list.html",
        context,
    )


# ============================================================
# CREATE ORDINARY FLO SALON STAFF
# KYT SUPER ADMIN OR FLO SALON SUPER ADMIN
# ============================================================

@salon_super_admin_required
def staff_create(request):
    salon = request.salon

    form = SalonStaffCreateForm(
        request.POST or None,
        salon=salon,
    )

    if request.method == "POST" and form.is_valid():

        temporary_password = secrets.token_urlsafe(12)

        with transaction.atomic():

            user = User.objects.create_staff(
                email=form.cleaned_data["email"],
                password=temporary_password,
                full_name=form.cleaned_data["full_name"],
                phone=form.cleaned_data["phone"],
                must_change_password=True,
            )

            SalonMembership.objects.create(
                salon=salon,
                user=user,
                role=form.cleaned_data["role"],
                is_active=True,
                is_salon_super_admin=False,
            )

            audit(
                request,
                "salon.staff.created",
                user,
            )

        messages.success(
            request,
            f"{user.full_name} has been added to FLO Salon.",
        )

        return render(
            request,
            "salon/staff/create.html",
            {
                "salon": salon,
                "form": None,
                "created_user": user,
                "temporary_password": temporary_password,
            },
        )

    return render(
        request,
        "salon/staff/create.html",
        {
            "salon": salon,
            "form": form,
        },
    )


# ============================================================
# CHANGE AN ORDINARY STAFF MEMBER'S SALON ROLE
# KYT SUPER ADMIN OR FLO SALON SUPER ADMIN
# ============================================================

@require_POST
@salon_super_admin_required
def staff_change_role(request, membership_id):
    salon = request.salon

    membership = get_object_or_404(
        SalonMembership.objects.select_related("user", "role"),
        pk=membership_id,
        salon=salon,
    )

    if membership.is_salon_super_admin:
        messages.error(
            request,
            "Remove the Salon Super Admin authority through "
            "the KyT administration process before changing "
            "this membership's role."
        )
        return redirect("salon:staff_list")

    if membership.user.is_super_admin:
        messages.error(
            request,
            "A KyT platform Super Admin account cannot have "
            "its Salon role changed through ordinary staff controls."
        )
        return redirect("salon:staff_list")

    role = get_object_or_404(
        SalonRole,
        pk=request.POST.get("role_id"),
        salon=salon,
    )

    membership.role = role
    membership.save(update_fields=["role"])

    audit(
        request,
        "salon.staff.role_changed",
        membership.user,
    )

    messages.success(
        request,
        f"{membership.user.full_name}'s Salon role was updated.",
    )

    return redirect("salon:staff_list")


# ============================================================
# ACTIVATE OR DEACTIVATE ORDINARY SALON STAFF MEMBERSHIP
# KYT SUPER ADMIN OR FLO SALON SUPER ADMIN
# ============================================================

@require_POST
@salon_super_admin_required
def staff_toggle_active(request, membership_id):
    salon = request.salon

    membership = get_object_or_404(
        SalonMembership.objects.select_related("user"),
        pk=membership_id,
        salon=salon,
    )

    if membership.user_id == request.user.id:
        messages.error(
            request,
            "You cannot deactivate your own Salon membership."
        )
        return redirect("salon:staff_list")

    if membership.is_salon_super_admin:
        messages.error(
            request,
            "A FLO Salon Super Admin can only be deactivated "
            "after their authority has been removed by "
            "the KyT Super Admin."
        )
        return redirect("salon:staff_list")

    if membership.user.is_super_admin:
        messages.error(
            request,
            "A KyT platform Super Admin membership cannot "
            "be deactivated through ordinary Salon staff controls."
        )
        return redirect("salon:staff_list")

    membership.is_active = not membership.is_active

    membership.save(update_fields=["is_active"])

    action = (
        "salon.staff.activated"
        if membership.is_active
        else "salon.staff.deactivated"
    )

    audit(
        request,
        action,
        membership.user,
    )

    messages.success(
        request,
        f"{membership.user.full_name}'s Salon membership "
        f"has been {'activated' if membership.is_active else 'deactivated'}.",
    )

    return redirect("salon:staff_list")


# ============================================================
# APPOINT FLO SALON SUPER ADMIN
# KYT SUPER ADMIN ONLY
# ============================================================

@require_POST
@kyt_super_admin_required
def appoint_salon_super_admin(request, membership_id):
    salon = request.salon

    with transaction.atomic():
        membership = get_object_or_404(
            SalonMembership.objects.select_for_update().select_related(
                "user"
            ),
            pk=membership_id,
            salon=salon,
            is_active=True,
        )

        if (
            not membership.user.is_active
            or not membership.user.is_staff_member
        ):
            messages.error(
                request,
                "Only an active staff account can be appointed "
                "as FLO Salon Super Admin."
            )
            return redirect("salon:staff_list")

        if membership.is_salon_super_admin:
            messages.info(
                request,
                "This staff member is already a FLO Salon Super Admin."
            )
            return redirect("salon:staff_list")

        membership.is_salon_super_admin = True
        membership.save(
            update_fields=["is_salon_super_admin"]
        )

        audit(
            request,
            "salon.super_admin.appointed",
            membership.user,
        )

    messages.success(
        request,
        f"{membership.user.full_name} has been appointed "
        "as FLO Salon Super Admin."
    )

    return redirect("salon:staff_list")


# ============================================================
# REMOVE FLO SALON SUPER ADMIN AUTHORITY
# KYT SUPER ADMIN ONLY
# PRIMARY ADMINISTRATOR IS PROTECTED
# ============================================================

@require_POST
@kyt_super_admin_required
def remove_salon_super_admin(request, membership_id):
    salon = request.salon

    with transaction.atomic():
        membership = get_object_or_404(
            SalonMembership.objects.select_for_update().select_related(
                "user"
            ),
            pk=membership_id,
            salon=salon,
        )

        if not membership.is_salon_super_admin:
            messages.info(
                request,
                "This staff member is not a FLO Salon Super Admin."
            )
            return redirect("salon:staff_list")

        primary_admin_email = os.environ.get(
            "FLO_ADMIN_EMAIL", ""
        ).strip().lower()

        if (
            primary_admin_email
            and membership.user.email.strip().lower()
            == primary_admin_email
        ):
            messages.error(
                request,
                "The primary FLO Salon Super Admin account "
                "is protected and cannot lose its authority."
            )
            return redirect("salon:staff_list")

        membership.is_salon_super_admin = False

        membership.save(
            update_fields=["is_salon_super_admin"]
        )

        audit(
            request,
            "salon.super_admin.removed",
            membership.user,
        )

    messages.success(
        request,
        f"FLO Salon Super Admin authority has been removed "
        f"from {membership.user.full_name}."
    )

    return redirect("salon:staff_list")


# ============================================================
# FLO SALON WEBSITE POST MANAGEMENT
# FLO SALON SUPER ADMIN ONLY
# ============================================================

@salon_super_admin_required
def salon_post_list(request):
    salon = request.salon

    posts = SalonPost.objects.filter(
        salon=salon
    ).select_related("author")

    context = {
        "salon": salon,
        "posts": posts,
        "total_posts": posts.count(),
        "draft_count": posts.filter(
            status=SalonPost.Status.DRAFT
        ).count(),
        "published_count": posts.filter(
            status=SalonPost.Status.PUBLISHED
        ).count(),
        "unpublished_count": posts.filter(
            status=SalonPost.Status.UNPUBLISHED
        ).count(),
    }

    return render(
        request,
        "salon/posts/list.html",
        context
    )


@salon_super_admin_required
def salon_post_create(request):
    salon = request.salon

    form = SalonPostForm(
        request.POST or None,
        request.FILES or None
    )

    if request.method == "POST" and form.is_valid():
        post = form.save(commit=False)
        post.salon = salon
        post.author = request.user
        post.save()

        messages.success(
            request,
            "Your FLO Salon website post has been created."
        )

        return redirect("salon:post_list")

    return render(
        request,
        "salon/posts/form.html",
        {
            "salon": salon,
            "form": form,
            "page_title": "Create Website Post",
            "button_text": "Save Post",
        }
    )


@salon_super_admin_required
def salon_post_edit(request, post_id):
    salon = request.salon

    post = get_object_or_404(
        SalonPost,
        pk=post_id,
        salon=salon
    )

    form = SalonPostForm(
        request.POST or None,
        request.FILES or None,
        instance=post
    )

    if request.method == "POST" and form.is_valid():
        updated_post = form.save(commit=False)
        updated_post.salon = salon
        updated_post.save()

        messages.success(
            request,
            "Your FLO Salon website post has been updated."
        )

        return redirect("salon:post_list")

    return render(
        request,
        "salon/posts/form.html",
        {
            "salon": salon,
            "form": form,
            "post": post,
            "page_title": "Edit Website Post",
            "button_text": "Update Post",
        }
    )


@require_POST
@salon_super_admin_required
def salon_post_publish(request, post_id):
    post = get_object_or_404(
        SalonPost,
        pk=post_id,
        salon=request.salon
    )

    post.status = SalonPost.Status.PUBLISHED
    post.published_at = timezone.now()
    post.save(
        update_fields=["status", "published_at", "updated_at"]
    )

    messages.success(
        request,
        f'"{post.title}" has been published.'
    )

    return redirect("salon:post_list")


@require_POST
@salon_super_admin_required
def salon_post_unpublish(request, post_id):
    post = get_object_or_404(
        SalonPost,
        pk=post_id,
        salon=request.salon
    )

    post.status = SalonPost.Status.UNPUBLISHED
    post.save(update_fields=["status", "updated_at"])

    messages.success(
        request,
        f'"{post.title}" has been unpublished.'
    )

    return redirect("salon:post_list")


@require_POST
@salon_super_admin_required
def salon_post_delete(request, post_id):
    post = get_object_or_404(
        SalonPost,
        pk=post_id,
        salon=request.salon
    )

    title = post.title
    post.delete()

    messages.success(
        request,
        f'"{title}" has been deleted.'
    )

    return redirect("salon:post_list")


# ============================================================
# PUBLIC FLO SALON WEBSITE
# ============================================================

def salon_website_home(request):
    salon = get_object_or_404(SalonProfile, is_active=True)
    now = timezone.now()

    review_form = CustomerReviewForm(request.POST or None)

    if request.method == "POST":
        if review_form.is_valid():
            if (
                request.user.is_authenticated
                and CustomerReview.objects.filter(
                    salon=salon,
                    user=request.user,
                ).exists()
            ):
                review_form.add_error(
                    None,
                    "You have already submitted a review for this salon."
                )
            else:
                review = review_form.save(commit=False)
                review.salon = salon
                review.status = CustomerReview.Status.PENDING

                if request.user.is_authenticated:
                    review.user = request.user

                review.save()

                messages.success(
                    request,
                    "Thank you! Your review has been submitted "
                    "and is awaiting approval."
                )
                return redirect("salon:website_home")

    posts = SalonPost.objects.filter(
        salon=salon,
        status=SalonPost.Status.PUBLISHED,
        published_at__isnull=False,
        published_at__lte=now,
    )[:6]

    services = SalonService.objects.filter(
        salon=salon,
        is_active=True,
    )[:8]

    hairstyles = Hairstyle.objects.filter(
        salon=salon,
        is_active=True,
    )[:8]

    gallery = GalleryImage.objects.filter(
        salon=salon,
        is_active=True,
    ).select_related("hairstyle", "service")[:8]

    promotions = Promotion.objects.filter(
        salon=salon,
        is_active=True,
        starts_at__lte=now,
        ends_at__gte=now,
    )[:4]

    reviews = CustomerReview.objects.filter(
        salon=salon,
        status=CustomerReview.Status.PUBLISHED,
    )[:6]

    return render(request, "salon/website/home.html", {
        "salon": salon,
        "posts": posts,
        "services": services,
        "hairstyles": hairstyles,
        "gallery": gallery,
        "promotions": promotions,
        "reviews": reviews,
        "review_form": review_form,
    })

def salon_whatsapp_redirect(request):
    salon = get_object_or_404(SalonProfile, is_active=True)

    # Keep only digits in the saved WhatsApp number.
    whatsapp_number = "".join(
        char for char in salon.whatsapp_number if char.isdigit()
    )

    if not whatsapp_number:
        return redirect("salon:website_home")

    enquiry_type = request.GET.get("type", "general")
    metadata = {"enquiry_type": enquiry_type}

    if enquiry_type == "service":
        service_id = request.GET.get("id")
        service = get_object_or_404(
            SalonService,
            id=service_id,
            salon=salon,
            is_active=True,
        )

        message = (
            f"Hello {salon.name}! I'm interested in your "
            f"{service.name} service. Please share the available "
            "styles, prices and appointment availability. Thank you!"
        )
        metadata["service_id"] = service.id
        metadata["service_name"] = service.name

    elif enquiry_type == "hairstyle":
        hairstyle_id = request.GET.get("id")
        hairstyle = get_object_or_404(
            Hairstyle,
            id=hairstyle_id,
            salon=salon,
            is_active=True,
        )

        message = (
            f"Hello {salon.name}! I'm interested in "
            f"{hairstyle.name}. Please share the available styles, "
            "prices and appointment availability. Thank you!"
        )
        metadata["hairstyle_id"] = hairstyle.id
        metadata["hairstyle_name"] = hairstyle.name

    else:
        message = (
            f"Hello {salon.name}! I found your website and would "
            "like to enquire about your beauty services. Please "
            "share your available services, prices and appointment "
            "availability. Thank you!"
        )

    SalonActivity.objects.create(
        salon=salon,
        event_type=SalonActivity.EventType.WHATSAPP_CLICK,
        page_path=request.path,
        metadata=metadata,
        ip_address=request.META.get("REMOTE_ADDR"),
    )

    whatsapp_url = (
        f"https://wa.me/{whatsapp_number}?"
        f"{urlencode({'text': message})}"
    )

    return HttpResponseRedirect(whatsapp_url)

def salon_website_posts(request):
    salon = get_object_or_404(SalonProfile, is_active=True)

    posts = SalonPost.objects.filter(
        salon=salon,
        status=SalonPost.Status.PUBLISHED,
        published_at__isnull=False,
        published_at__lte=timezone.now(),
    )

    return render(request, "salon/website/posts.html", {
        "salon": salon,
        "posts": posts,
    })


def salon_website_post_detail(request, slug):
    salon = get_object_or_404(SalonProfile, is_active=True)

    post = get_object_or_404(
        SalonPost,
        salon=salon,
        slug=slug,
        status=SalonPost.Status.PUBLISHED,
        published_at__isnull=False,
        published_at__lte=timezone.now(),
    )

    return render(request, "salon/website/post_detail.html", {
        "salon": salon,
        "post": post,
        "preview_mode": False,
    })


@salon_super_admin_required
def salon_post_preview(request, post_id):
    post = get_object_or_404(
        SalonPost,
        pk=post_id,
        salon=request.salon,
    )

    return render(request, "salon/website/post_detail.html", {
        "salon": request.salon,
        "post": post,
        "preview_mode": True,
    })

# ============================================================
# FLO SALON PROFILE AND BRANDING
# ============================================================

@salon_super_admin_required
def profile_edit(request):
    salon = request.salon

    form = SalonProfileForm(
        request.POST or None,
        request.FILES or None,
        instance=salon,
    )

    if request.method == "POST" and form.is_valid():
        form.save()

        messages.success(
            request,
            "FLO Salon profile and branding updated successfully.",
        )

        return redirect("salon:profile_edit")

    return render(
        request,
        "salon/profile_edit.html",
        {
            "salon": salon,
            "form": form,
        },
    )

# ============================================================
# FLO SALON SERVICES MANAGEMENT
# ============================================================

@salon_super_admin_required
def service_list(request):
    salon = request.salon

    services = SalonService.objects.filter(
        salon=salon
    ).order_by("name")

    return render(
        request,
        "salon/services/list.html",
        {
            "salon": salon,
            "services": services,
        },
    )


@salon_super_admin_required
def service_create(request):
    salon = request.salon

    form = SalonServiceForm(
        request.POST or None,
        request.FILES or None,
    )

    if request.method == "POST" and form.is_valid():
        service = form.save(commit=False)
        service.salon = salon
        service.save()

        messages.success(
            request,
            f"{service.name} was added successfully.",
        )

        return redirect("salon:service_list")

    return render(
        request,
        "salon/services/form.html",
        {
            "salon": salon,
            "form": form,
            "page_title": "Add New Service",
            "button_text": "Add Service",
        },
    )


@salon_super_admin_required
def service_edit(request, service_id):
    salon = request.salon

    service = get_object_or_404(
        SalonService,
        pk=service_id,
        salon=salon,
    )

    form = SalonServiceForm(
        request.POST or None,
        request.FILES or None,
        instance=service,
    )

    if request.method == "POST" and form.is_valid():
        form.save()

        messages.success(
            request,
            f"{service.name} was updated successfully.",
        )

        return redirect("salon:service_list")

    return render(
        request,
        "salon/services/form.html",
        {
            "salon": salon,
            "service": service,
            "form": form,
            "page_title": "Edit Service",
            "button_text": "Save Changes",
        },
    )


@salon_super_admin_required
def service_delete(request, service_id):
    salon = request.salon

    service = get_object_or_404(
        SalonService,
        pk=service_id,
        salon=salon,
    )

    if request.method == "POST":
        service_name = service.name
        service.delete()

        messages.success(
            request,
            f"{service_name} was deleted successfully.",
        )

        return redirect("salon:service_list")

    return render(
        request,
        "salon/services/confirm_delete.html",
        {
            "salon": salon,
            "service": service,
        },
    )

# ============================================================
# FLO SALON HAIRSTYLE MANAGEMENT
# ============================================================

@salon_super_admin_required
def hairstyle_list(request):
    salon = request.salon

    hairstyles = Hairstyle.objects.filter(
        salon=salon
    ).select_related("service").order_by("name")

    return render(
        request,
        "salon/hairstyles/list.html",
        {
            "salon": salon,
            "hairstyles": hairstyles,
        },
    )


@salon_super_admin_required
def hairstyle_create(request):
    salon = request.salon

    form = HairstyleForm(
        request.POST or None,
        request.FILES or None,
        salon=salon,
    )

    if request.method == "POST" and form.is_valid():
        hairstyle = form.save(commit=False)
        hairstyle.salon = salon
        hairstyle.save()

        messages.success(
            request,
            f"{hairstyle.name} was added successfully.",
        )

        return redirect("salon:hairstyle_list")

    return render(
        request,
        "salon/hairstyles/form.html",
        {
            "salon": salon,
            "form": form,
            "page_title": "Add New Hairstyle",
            "button_text": "Add Hairstyle",
        },
    )


@salon_super_admin_required
def hairstyle_edit(request, hairstyle_id):
    salon = request.salon

    hairstyle = get_object_or_404(
        Hairstyle,
        pk=hairstyle_id,
        salon=salon,
    )

    form = HairstyleForm(
        request.POST or None,
        request.FILES or None,
        instance=hairstyle,
        salon=salon,
    )

    if request.method == "POST" and form.is_valid():
        form.save()

        messages.success(
            request,
            f"{hairstyle.name} was updated successfully.",
        )

        return redirect("salon:hairstyle_list")

    return render(
        request,
        "salon/hairstyles/form.html",
        {
            "salon": salon,
            "hairstyle": hairstyle,
            "form": form,
            "page_title": "Edit Hairstyle",
            "button_text": "Save Changes",
        },
    )


@salon_super_admin_required
def hairstyle_delete(request, hairstyle_id):
    salon = request.salon

    hairstyle = get_object_or_404(
        Hairstyle,
        pk=hairstyle_id,
        salon=salon,
    )

    if request.method == "POST":
        hairstyle_name = hairstyle.name
        hairstyle.delete()

        messages.success(
            request,
            f"{hairstyle_name} was deleted successfully.",
        )

        return redirect("salon:hairstyle_list")

    return render(
        request,
        "salon/hairstyles/confirm_delete.html",
        {
            "salon": salon,
            "hairstyle": hairstyle,
        },
    )

# ============================================================
# FLO SALON GALLERY MANAGEMENT
# ============================================================

@salon_super_admin_required
def gallery_list(request):
    salon = request.salon

    gallery_images = (
        GalleryImage.objects
        .filter(salon=salon)
        .select_related("hairstyle", "service")
        .order_by("position", "-created_at")
    )

    return render(
        request,
        "salon/gallery/list.html",
        {
            "salon": salon,
            "gallery_images": gallery_images,
        },
    )


@salon_super_admin_required
def gallery_create(request):
    salon = request.salon

    form = GalleryImageForm(
        request.POST or None,
        request.FILES or None,
        salon=salon,
    )

    if request.method == "POST" and form.is_valid():
        gallery_image = form.save(commit=False)
        gallery_image.salon = salon
        gallery_image.save()

        messages.success(
            request,
            "Gallery photo was uploaded successfully.",
        )

        return redirect("salon:gallery_list")

    return render(
        request,
        "salon/gallery/form.html",
        {
            "salon": salon,
            "form": form,
            "page_title": "Upload Gallery Photo",
            "button_text": "Upload Photo",
        },
    )


@salon_super_admin_required
def gallery_edit(request, gallery_id):
    salon = request.salon

    gallery_image = get_object_or_404(
        GalleryImage,
        pk=gallery_id,
        salon=salon,
    )

    form = GalleryImageForm(
        request.POST or None,
        request.FILES or None,
        instance=gallery_image,
        salon=salon,
    )

    if request.method == "POST" and form.is_valid():
        form.save()

        messages.success(
            request,
            "Gallery photo was updated successfully.",
        )

        return redirect("salon:gallery_list")

    return render(
        request,
        "salon/gallery/form.html",
        {
            "salon": salon,
            "gallery_image": gallery_image,
            "form": form,
            "page_title": "Edit Gallery Photo",
            "button_text": "Save Changes",
        },
    )


@salon_super_admin_required
def gallery_delete(request, gallery_id):
    salon = request.salon

    gallery_image = get_object_or_404(
        GalleryImage,
        pk=gallery_id,
        salon=salon,
    )

    if request.method == "POST":
        gallery_image.delete()

        messages.success(
            request,
            "Gallery photo was deleted successfully.",
        )

        return redirect("salon:gallery_list")

    return render(
        request,
        "salon/gallery/confirm_delete.html",
        {
            "salon": salon,
            "gallery_image": gallery_image,
        },
    )
# ============================================================
# FLO SALON PROMOTION MANAGEMENT
# ============================================================

@salon_super_admin_required
def promotion_list(request):
    salon = request.salon

    promotions = Promotion.objects.filter(
        salon=salon,
    ).order_by("-starts_at")

    return render(
        request,
        "salon/promotions/list.html",
        {
            "salon": salon,
            "promotions": promotions,
            "now": timezone.now(),
        },
    )


@salon_super_admin_required
def promotion_create(request):
    salon = request.salon

    form = PromotionForm(
        request.POST or None,
        request.FILES or None,
        salon=salon,
    )

    if request.method == "POST" and form.is_valid():
        promotion = form.save(commit=False)
        promotion.salon = salon
        promotion.save()

        messages.success(
            request,
            "Promotion was created successfully.",
        )

        return redirect("salon:promotion_list")

    return render(
        request,
        "salon/promotions/form.html",
        {
            "salon": salon,
            "form": form,
            "page_title": "Create Promotion",
            "button_text": "Create Promotion",
        },
    )


@salon_super_admin_required
def promotion_edit(request, promotion_id):
    salon = request.salon

    promotion = get_object_or_404(
        Promotion,
        pk=promotion_id,
        salon=salon,
    )

    form = PromotionForm(
        request.POST or None,
        request.FILES or None,
        instance=promotion,
        salon=salon,
    )

    if request.method == "POST" and form.is_valid():
        form.save()

        messages.success(
            request,
            "Promotion was updated successfully.",
        )

        return redirect("salon:promotion_list")

    return render(
        request,
        "salon/promotions/form.html",
        {
            "salon": salon,
            "promotion": promotion,
            "form": form,
            "page_title": "Edit Promotion",
            "button_text": "Save Changes",
        },
    )


@salon_super_admin_required
def promotion_delete(request, promotion_id):
    salon = request.salon

    promotion = get_object_or_404(
        Promotion,
        pk=promotion_id,
        salon=salon,
    )

    if request.method == "POST":
        promotion.delete()

        messages.success(
            request,
            "Promotion was deleted successfully.",
        )

        return redirect("salon:promotion_list")

    return render(
        request,
        "salon/promotions/confirm_delete.html",
        {
            "salon": salon,
            "promotion": promotion,
        },
    )

# ============================================================
# FLO SALON CUSTOMER REVIEW MANAGEMENT
# ============================================================

@salon_super_admin_required
def review_list(request):
    salon = request.salon

    status = request.GET.get("status", "all")

    reviews = CustomerReview.objects.filter(
        salon=salon,
    )

    if status in [
        CustomerReview.Status.PENDING,
        CustomerReview.Status.PUBLISHED,
        CustomerReview.Status.HIDDEN,
    ]:
        reviews = reviews.filter(status=status)
    else:
        status = "all"

    return render(
        request,
        "salon/reviews/list.html",
        {
            "salon": salon,
            "reviews": reviews,
            "selected_status": status,
            "pending_count": CustomerReview.objects.filter(
                salon=salon,
                status=CustomerReview.Status.PENDING,
            ).count(),
            "published_count": CustomerReview.objects.filter(
                salon=salon,
                status=CustomerReview.Status.PUBLISHED,
            ).count(),
            "hidden_count": CustomerReview.objects.filter(
                salon=salon,
                status=CustomerReview.Status.HIDDEN,
            ).count(),
        },
    )


@salon_super_admin_required
@require_POST
def review_update_status(request, review_id, status):
    salon = request.salon

    allowed_statuses = [
        CustomerReview.Status.PENDING,
        CustomerReview.Status.PUBLISHED,
        CustomerReview.Status.HIDDEN,
    ]

    if status not in allowed_statuses:
        messages.error(request, "Invalid review status.")
        return redirect("salon:review_list")

    review = get_object_or_404(
        CustomerReview,
        pk=review_id,
        salon=salon,
    )

    review.status = status
    review.save(update_fields=["status", "updated_at"])

    if status == CustomerReview.Status.PUBLISHED:
        messages.success(
            request,
            "Customer review approved and published successfully.",
        )
    elif status == CustomerReview.Status.HIDDEN:
        messages.success(
            request,
            "Customer review hidden successfully.",
        )
    else:
        messages.success(
            request,
            "Customer review returned to pending approval.",
        )

    return redirect("salon:review_list")

# ============================================================
# FLO SALON CUSTOMER DIRECTORY
# KYT SUPER ADMIN OR FLO SALON SUPER ADMIN ONLY
# ============================================================

@salon_super_admin_required
def salon_customer_list(request):
    salon = request.salon

    customers = (
        SalonCustomer.objects
        .filter(salon=salon)
        .select_related("created_by")
        .prefetch_related(
            "preferred_services",
            "preferred_hairstyles",
        )
        .order_by("full_name")
    )

    search = request.GET.get("q", "").strip()

    if search:
        customers = customers.filter(
            Q(full_name__icontains=search)
            | Q(phone__icontains=search)
        )

    return render(
        request,
        "salon/customers/list.html",
        {
            "salon": salon,
            "customers": customers,
            "search": search,
            "total_customers": SalonCustomer.objects.filter(
                salon=salon
            ).count(),
        },
    )


@salon_super_admin_required
def salon_customer_create(request):
    salon = request.salon

    form = SalonCustomerForm(
        request.POST or None,
        salon=salon,
    )

    if request.method == "POST" and form.is_valid():
        customer = form.save(commit=False)
        customer.salon = salon
        customer.created_by = request.user
        customer.save()
        form.save_m2m()

        messages.success(
            request,
            f"{customer.full_name} was added successfully.",
        )

        return redirect("salon:customer_list")

    return render(
        request,
        "salon/customers/form.html",
        {
            "salon": salon,
            "form": form,
            "page_title": "Add Salon Customer",
            "button_text": "Save Customer",
        },
    )


@salon_super_admin_required
def salon_customer_edit(request, customer_id):
    salon = request.salon

    customer = get_object_or_404(
        SalonCustomer,
        pk=customer_id,
        salon=salon,
    )

    form = SalonCustomerForm(
        request.POST or None,
        instance=customer,
        salon=salon,
    )

    if request.method == "POST" and form.is_valid():
        updated_customer = form.save(commit=False)
        updated_customer.salon = salon
        updated_customer.save()
        form.save_m2m()

        messages.success(
            request,
            f"{customer.full_name} was updated successfully.",
        )

        return redirect("salon:customer_list")

    return render(
        request,
        "salon/customers/form.html",
        {
            "salon": salon,
            "customer": customer,
            "form": form,
            "page_title": "Edit Salon Customer",
            "button_text": "Update Customer",
        },
    )


@salon_super_admin_required
@require_POST
def salon_customer_delete(request, customer_id):
    customer = get_object_or_404(
        SalonCustomer,
        pk=customer_id,
        salon=request.salon,
    )

    customer_name = customer.full_name

    try:
        customer.delete()
    except ProtectedError:
        messages.error(
            request,
            f"{customer_name} cannot be deleted because "
            "existing salon visit records are linked to this customer.",
        )
        return redirect("salon:customer_list")

    messages.success(
        request,
        f"{customer_name} was deleted successfully.",
    )

    return redirect("salon:customer_list")



