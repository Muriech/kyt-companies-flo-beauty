
import secrets

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils import timezone

from apps.accounts.models import Permission, Role
from apps.accounts.permissions import SUPER_ONLY
from apps.core.models import AuditLog
from apps.core.utils import audit

from .access import staff_required
from .forms import CustomerCreateForm, CustomerForm, RoleForm, SetPasswordForm, StaffForm

User = get_user_model()


# ------------------------------------------------------------------ customers

@staff_required("customers.view")
def customers(request):
    qs = User.objects.filter(is_staff_member=False).annotate(order_count=Count("orders"))
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(email__icontains=q) | Q(phone__icontains=q))
    page = Paginator(qs.order_by("-date_joined"), 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/customers.html", {"page": page, "q": q})


@staff_required("customers.create")
def customer_create(request):
    form = CustomerCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        c = User.objects.create_customer(d["email"], d["password"], full_name=d["full_name"], phone=d["phone"])
        audit(request, "customer.created_by_staff", c)
        messages.success(request, "Customer account created.")
        return redirect("dashboard:customer_edit", pk=c.pk)
    return render(request, "dashboard/customer_form.html", {"form": form, "customer": None})


@staff_required("customers.view")
def customer_edit(request, pk):
    c = get_object_or_404(User, pk=pk, is_staff_member=False)
    can_edit = request.user.has_perm_code("customers.edit")
    form = CustomerForm(request.POST or None, instance=c)
    if request.method == "POST":
        if not can_edit:
            raise PermissionDenied
        if form.is_valid():
            form.save()
            audit(request, "customer.edited", c, fields=",".join(form.changed_data))
            messages.success(request, "Customer updated.")
            return redirect("dashboard:customer_edit", pk=c.pk)
    if not can_edit:
        for f in form.fields.values():
            f.disabled = True
    return render(request, "dashboard/customer_form.html", {
        "form": form, "customer": c, "can_edit": can_edit,
        "can_reset": request.user.has_perm_code("customers.reset_password"),
        "orders": c.orders.all()[:20] if request.user.has_perm_code("orders.view") else [],
        "pw_form": SetPasswordForm()})


@require_POST
@staff_required("customers.reset_password")
def customer_reset_password(request, pk):
    c = get_object_or_404(User, pk=pk, is_staff_member=False)
    form = SetPasswordForm(request.POST, user=c)
    if form.is_valid():
        c.set_password(form.cleaned_data["password"])
        c.save(update_fields=["password"])
        audit(request, "customer.password_reset_by_staff", c)
        messages.success(request, "Password reset. Tell the customer their new password.")
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("dashboard:customer_edit", pk=pk)


# ------------------------------------------------------------------ staff users

def _guard_target(request, target):
    """Nobody may edit the Super Admin unless they are one."""
    if target.is_super_admin and not request.user.is_super_admin:
        raise PermissionDenied


def _can_assign_roles(user):
    """Super Admin can assign roles; delegated users need users.assign_roles."""
    return user.is_super_admin or user.has_perm_code("users.assign_roles")


@staff_required("users.view")
def staff_list(request):
    qs = User.objects.filter(is_staff_member=True, archived_at__isnull=True).prefetch_related("roles").order_by("full_name")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(email__icontains=q))
    return render(request, "dashboard/staff_list.html", {"staff": qs, "q": q})


@staff_required("users.create")
def staff_create(request):
    can_roles = _can_assign_roles(request.user)

    form = StaffForm(
        request.POST or None,
        can_assign_roles=can_roles,
        creating=True,
    )

    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        temp = d.get("password") or secrets.token_urlsafe(9)

        with transaction.atomic():
            u = User.objects.create_staff(
                d["email"],
                temp,
                full_name=d["full_name"],
                phone=d.get("phone") or "",
            )
            u.must_change_password = True
            u.save(update_fields=["must_change_password"])

            if can_roles:
                u.roles.set(d.get("roles") or [])

            audit(
                request,
                "staff.created",
                u,
                roles=",".join(r.name for r in (d.get("roles") or [])),
            )

        request.session["shown_temp_password"] = {
            "email": u.email,
            "password": temp,
        }
        messages.success(request, "Staff account created.")
        return redirect("dashboard:staff_edit", pk=u.pk)

    return render(request, "dashboard/staff_form.html", {
        "form": form,
        "member": None,
    })


@staff_required("users.view")
def staff_edit(request, pk):
    m = get_object_or_404(User, pk=pk, is_staff_member=True, archived_at__isnull=True)
    u = request.user

    _guard_target(request, m)

    can_edit = u.has_perm_code("users.edit")
    can_roles = _can_assign_roles(u) and not m.is_super_admin
    can_extra_permissions = u.is_super_admin and not m.is_super_admin

    form = StaffForm(
        request.POST or None,
        instance=m,
        can_assign_roles=can_roles,
    )

    if request.method == "POST":
        if not can_edit:
            raise PermissionDenied

        with transaction.atomic():
            m = get_object_or_404(
                User.objects.select_for_update(),
                pk=pk,
                is_staff_member=True,
                archived_at__isnull=True,
            )
            _guard_target(request, m)

            can_roles = _can_assign_roles(u) and not m.is_super_admin
            can_extra_permissions = u.is_super_admin and not m.is_super_admin

            form = StaffForm(
                request.POST,
                instance=m,
                can_assign_roles=can_roles,
            )

            if form.is_valid():
                form.save()

                if can_roles:
                    m.roles.set(form.cleaned_data.get("roles") or [])

                if can_extra_permissions:
                    selected = set(request.POST.getlist("perm"))
                    m.extra_permissions.set(
                        Permission.objects.filter(
                            codename__in=selected
                        ).exclude(codename__in=SUPER_ONLY)
                    )

                audit(
                    request,
                    "staff.edited",
                    m,
                    roles=",".join(r.name for r in m.roles.all()),
                )

                messages.success(
                    request,
                    "Saved. Changes apply immediately.",
                )
                return redirect("dashboard:staff_edit", pk=m.pk)

    if not can_edit:
        for f in form.fields.values():
            f.disabled = True

    perms_by_group = {}
    for p in Permission.objects.exclude(codename__in=SUPER_ONLY):
        perms_by_group.setdefault(p.group, []).append(p)

    temp = (
        request.session.pop("shown_temp_password", None)
        if request.session.get("shown_temp_password", {}).get("email") == m.email
        else None
    )

    return render(request, "dashboard/staff_form.html", {
        "form": form,
        "member": m,
        "can_edit": can_edit,
        "can_roles": can_roles,
        "can_extra_permissions": can_extra_permissions,
        "perms_by_group": perms_by_group,
        "extra": set(m.extra_permissions.values_list("codename", flat=True)),
        "temp": temp,
        "effective": sorted(m.permission_codes()) if not m.is_super_admin else ["*"],
        "can_suspend": u.has_perm_code("users.suspend") and m.pk != u.pk and not m.is_super_admin,
        "can_archive": u.is_super_admin and m.pk != u.pk and not m.is_super_admin,
        "can_reset": u.has_perm_code("users.reset_password") and not m.is_super_admin,
        "pw_form": SetPasswordForm(),
        "recent": AuditLog.objects.filter(user=m)[:10] if u.has_perm_code("audit.view") else [],
    })


@require_POST
@staff_required("users.suspend")
def staff_toggle_active(request, pk):
    with transaction.atomic():
        m = get_object_or_404(
            User.objects.select_for_update(),
            pk=pk,
            is_staff_member=True,
            archived_at__isnull=True,
        )

        if m.pk == request.user.pk or m.is_super_admin:
            raise PermissionDenied

        m.is_active = not m.is_active
        m.save(update_fields=["is_active"])

        audit(
            request,
            "staff.activated" if m.is_active else "staff.suspended",
            m,
        )

    messages.success(
        request,
        f"{m.full_name} is now {'active' if m.is_active else 'suspended'}.",
    )
    return redirect("dashboard:staff_edit", pk=pk)


@require_POST
@staff_required("users.reset_password")
def staff_reset_password(request, pk):
    with transaction.atomic():
        m = get_object_or_404(
            User.objects.select_for_update(),
            pk=pk,
            is_staff_member=True,
            archived_at__isnull=True,
        )

        if m.is_super_admin:
            raise PermissionDenied

        form = SetPasswordForm(request.POST, user=m)
        if form.is_valid():
            m.set_password(form.cleaned_data["password"])
            m.must_change_password = True
            m.save(update_fields=["password", "must_change_password"])
            audit(request, "staff.password_reset", m)
            messages.success(
                request,
                "Password reset. They must choose a new one at next login.",
            )
        else:
            messages.error(
                request,
                "; ".join(e for errs in form.errors.values() for e in errs),
            )

    return redirect("dashboard:staff_edit", pk=pk)


@require_POST
@staff_required("users.view")
def staff_delete(request, pk):
    """Move a staff account to the recoverable Recycle Bin."""
    if not request.user.is_super_admin:
        raise PermissionDenied

    with transaction.atomic():
        m = get_object_or_404(
            User.objects.select_for_update(),
            pk=pk,
            is_staff_member=True,
            archived_at__isnull=True,
        )

        if m.pk == request.user.pk or m.is_super_admin:
            raise PermissionDenied

        m.was_active_before_archive = m.is_active
        m.is_active = False
        m.archived_at = timezone.now()
        m.archived_by = request.user
        m.save(update_fields=[
            "was_active_before_archive",
            "is_active",
            "archived_at",
            "archived_by",
        ])

        audit(request, "staff.archived", m)

    messages.success(request, f"{m.full_name} was moved to the Recycle Bin.")
    return redirect("dashboard:staff_list")


@staff_required("users.view")
def staff_recycle_bin(request):
    """Show archived staff accounts. Super Admin only."""
    if not request.user.is_super_admin:
        raise PermissionDenied

    qs = (
        User.objects.filter(
            is_staff_member=True,
            archived_at__isnull=False,
        )
        .select_related("archived_by")
        .order_by("-archived_at")
    )

    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(
            Q(full_name__icontains=q) | Q(email__icontains=q)
        )

    return render(request, "dashboard/staff_recycle_bin.html", {
        "staff": qs,
        "q": q,
    })


@require_POST
@staff_required("users.view")
def staff_restore(request, pk):
    """Restore an archived staff account to its previous active status."""
    if not request.user.is_super_admin:
        raise PermissionDenied

    with transaction.atomic():
        m = get_object_or_404(
            User.objects.select_for_update(),
            pk=pk,
            is_staff_member=True,
            archived_at__isnull=False,
        )

        if m.is_super_admin:
            raise PermissionDenied

        m.is_active = m.was_active_before_archive
        m.archived_at = None
        m.archived_by = None
        m.was_active_before_archive = True
        m.save(update_fields=[
            "is_active",
            "archived_at",
            "archived_by",
            "was_active_before_archive",
        ])

        audit(request, "staff.restored", m)

    messages.success(
        request,
        f"{m.full_name} was restored. "
        f"Account status: {'Active' if m.is_active else 'Suspended'}.",
    )
    return redirect("dashboard:staff_recycle_bin")


# ------------------------------------------------------------------ roles

@staff_required("roles.manage")
def roles(request):
    return render(request, "dashboard/roles.html", {
        "roles": Role.objects.annotate(n=Count("users")).prefetch_related("permissions")
    })


@staff_required("roles.manage")
def role_edit(request, pk=None):
    role = get_object_or_404(Role, pk=pk) if pk else None
    form = RoleForm(request.POST or None, instance=role)
    perms_by_group = {}

    for p in Permission.objects.exclude(codename__in=SUPER_ONLY):
        perms_by_group.setdefault(p.group, []).append(p)

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            r = form.save()
            r.permissions.set(
                Permission.objects.filter(
                    codename__in=request.POST.getlist("perm")
                ).exclude(codename__in=SUPER_ONLY)
            )
            audit(
                request,
                "role.saved",
                r,
                permissions=",".join(sorted(p.codename for p in r.permissions.all())),
            )

        messages.success(request, "Role saved. Everyone with this role is updated immediately.")
        return redirect("dashboard:roles")

    return render(request, "dashboard/role_form.html", {
        "form": form,
        "role": role,
        "perms_by_group": perms_by_group,
        "selected": set(role.permissions.values_list("codename", flat=True)) if role else set(),
    })


@require_POST
@staff_required("roles.manage")
def role_delete(request, pk):
    r = get_object_or_404(Role, pk=pk)

    if r.is_system:
        messages.error(request, "The built-in roles cannot be deleted. You can change what they allow.")
    else:
        audit(request, "role.deleted", None, name=r.name)
        r.delete()
        messages.success(request, "Role deleted.")

    return redirect("dashboard:roles")
