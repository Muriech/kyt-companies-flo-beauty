import os

from apps.accounts.models import Permission, Role

from .helpers import Base


class PermissionTests(Base):
    def setUp(self):
        super().setUp()
        self._previous_admin_email = os.environ.get("FLO_ADMIN_EMAIL")
        os.environ["FLO_ADMIN_EMAIL"] = "boss@example.com"

    def tearDown(self):
        if self._previous_admin_email is None:
            os.environ.pop("FLO_ADMIN_EMAIL", None)
        else:
            os.environ["FLO_ADMIN_EMAIL"] = self._previous_admin_email
        super().tearDown()
    def test_admin_without_permission_is_blocked_everywhere(self):
        admin = self.make_staff("a@example.com", perms=["customers.create"])
        self.login_staff(admin)
        self.assertEqual(self.client.get("/dashboard/customers/new/").status_code, 200)
        for url in ["/dashboard/products/", "/dashboard/products/new/", "/dashboard/reports/finance/", "/dashboard/settings/",
                    "/dashboard/roles/", "/dashboard/staff/", "/dashboard/orders/", "/dashboard/audit/", "/dashboard/payments/"]:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_menu_only_shows_allowed_items(self):
        self.login_staff(self.make_staff(perms=["products.view"]))
        html = self.client.get("/dashboard/").content.decode()
        self.assertIn("/dashboard/products/", html)
        self.assertNotIn("/dashboard/reports/finance/", html)
        self.assertNotIn("/dashboard/orders/", html)

    def test_permission_change_takes_effect_immediately(self):
        s = self.make_staff(roles=["Stock Manager"])
        self.login_staff(s)
        self.assertEqual(self.client.get("/dashboard/inventory/").status_code, 200)
        Role.objects.get(name="Stock Manager").permissions.remove(Permission.objects.get(codename="inventory.view"))
        self.assertEqual(self.client.get("/dashboard/inventory/").status_code, 403)

    def test_super_admin_creates_role_and_assigns(self):
        boss = self.make_staff("boss@example.com", super_admin=True)
        self.login_staff(boss)
        r = self.client.post("/dashboard/roles/new/", {"name": "Cashier", "description": "x", "perm": ["orders.view", "payments.view", "settings.manage", "roles.manage"]})
        self.assertEqual(r.status_code, 302)
        role = Role.objects.get(name="Cashier")
        self.assertEqual(set(role.permissions.values_list("codename", flat=True)), {"orders.view", "payments.view"})  # super-only stripped

    def test_admin_cannot_assign_roles_or_escalate(self):
        admin = self.make_staff("a@example.com", perms=["users.create", "users.edit", "users.view"])
        self.login_staff(admin)
        r = self.client.post("/dashboard/staff/new/", {"full_name": "New Guy", "email": "n@example.com", "phone": "", "password": "", "roles": [Role.objects.get(name="Admin").pk]})
        self.assertEqual(r.status_code, 302)
        from django.contrib.auth import get_user_model
        new = get_user_model().objects.get(email="n@example.com")
        self.assertEqual(new.roles.count(), 0)          # no roles because creator lacks roles.manage
        self.assertTrue(new.must_change_password)
        # cannot give themselves permissions
        self.client.post(f"/dashboard/staff/{admin.pk}/", {"full_name": "A", "email": "a@example.com", "phone": "", "perm": ["reports.financial"]})
        self.assertFalse(admin.has_perm_code("reports.financial"))
        self.assertEqual(self.client.get("/dashboard/roles/").status_code, 403)

    def test_super_only_permissions_never_delegated(self):
        s = self.make_staff(perms=["settings.manage", "audit.view", "roles.manage"])
        self.assertEqual(s.permission_codes(), set())

    def test_nobody_can_modify_or_suspend_super_admin(self):
        boss = self.make_staff("boss@example.com", super_admin=True)
        admin = self.make_staff("a@example.com", perms=["users.edit", "users.suspend", "users.reset_password", "users.view"])
        self.login_staff(admin)
        self.assertEqual(self.client.post(f"/dashboard/staff/{boss.pk}/toggle/").status_code, 403)
        self.assertEqual(self.client.post(f"/dashboard/staff/{boss.pk}/password/", {"password": "NewPassw0rd!x"}).status_code, 403)
        self.assertEqual(self.client.post(f"/dashboard/staff/{boss.pk}/", {"full_name": "Hacked", "email": boss.email}).status_code, 403)

    def test_cannot_suspend_self_and_suspended_staff_locked_out(self):
        boss = self.make_staff("boss@example.com", super_admin=True)
        a = self.make_staff("a@example.com", roles=["Admin"])
        self.login_staff(boss)
        self.assertEqual(self.client.post(f"/dashboard/staff/{boss.pk}/toggle/").status_code, 403)
        self.client.post(f"/dashboard/staff/{a.pk}/toggle/")
        a.refresh_from_db()
        self.assertFalse(a.is_active)
        self.client.logout()
        r = self.client.post("/staff/identify/", {"identifier": "a@example.com"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Staff account not found")

    def test_staff_created_by_super_admin_gets_role_and_temp_password(self):
        boss = self.make_staff("boss@example.com", super_admin=True)
        self.login_staff(boss)
        r = self.client.post("/dashboard/staff/new/", {"full_name": "Packer", "email": "p@example.com", "phone": "0711000111", "password": "", "roles": [Role.objects.get(name="Packing Staff").pk]}, follow=True)
        self.assertContains(r, "Temporary password")
        from django.contrib.auth import get_user_model
        p = get_user_model().objects.get(email="p@example.com")
        self.assertTrue(p.has_perm_code("orders.pack"))
        self.assertFalse(p.has_perm_code("reports.sales"))

    def test_must_change_password_forced(self):
        s = self.make_staff(roles=["Admin"])
        s.must_change_password = True
        s.save()
        self.login_staff(s)
        self.assertRedirects(self.client.get("/dashboard/"), "/dashboard/password/")

    def test_audit_log_immutable_and_written(self):
        from apps.core.models import AuditLog
        boss = self.make_staff("boss@example.com", super_admin=True)
        self.login_staff(boss)
        self.client.post("/dashboard/categories/new/", {"name": "Hair", "is_active": "on"})
        entry = AuditLog.objects.filter(action="category.saved").first()
        self.assertIsNotNone(entry)
        with self.assertRaises(PermissionError):
            entry.delete()
        entry.action = "x"
        with self.assertRaises(PermissionError):
            entry.save()


    def test_super_admin_can_archive_and_restore_staff(self):
        from apps.core.models import AuditLog

        boss = self.make_staff("boss@example.com", super_admin=True)
        member = self.make_staff("archive@example.com")
        self.login_staff(boss)

        response = self.client.post(
            f"/dashboard/staff/{member.pk}/delete/"
        )
        self.assertEqual(response.status_code, 302)

        member.refresh_from_db()
        self.assertFalse(member.is_active)
        self.assertIsNotNone(member.archived_at)
        self.assertEqual(member.archived_by_id, boss.pk)
        self.assertTrue(
            AuditLog.objects.filter(action="staff.archived").exists()
        )

        response = self.client.get("/dashboard/staff/recycle-bin/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "archive@example.com")

        response = self.client.post(
            f"/dashboard/staff/{member.pk}/restore/"
        )
        self.assertEqual(response.status_code, 302)

        member.refresh_from_db()
        self.assertTrue(member.is_active)
        self.assertIsNone(member.archived_at)
        self.assertIsNone(member.archived_by_id)
        self.assertTrue(
            AuditLog.objects.filter(action="staff.restored").exists()
        )

    def test_archived_staff_cannot_start_staff_login(self):
        boss = self.make_staff("boss@example.com", super_admin=True)
        member = self.make_staff("archived@example.com")
        self.login_staff(boss)

        self.client.post(
            f"/dashboard/staff/{member.pk}/delete/"
        )

        self.client.logout()
        response = self.client.post(
            "/staff/identify/",
            {"identifier": "archived@example.com"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Staff account not found")

    def test_restore_preserves_previously_suspended_status(self):
        boss = self.make_staff("boss@example.com", super_admin=True)
        member = self.make_staff("suspended@example.com")
        member.is_active = False
        member.save(update_fields=["is_active"])

        self.login_staff(boss)
        response = self.client.post(
            f"/dashboard/staff/{member.pk}/delete/"
        )
        self.assertEqual(response.status_code, 302)

        member.refresh_from_db()
        self.assertFalse(member.was_active_before_archive)

        response = self.client.post(
            f"/dashboard/staff/{member.pk}/restore/"
        )
        self.assertEqual(response.status_code, 302)

        member.refresh_from_db()
        self.assertFalse(member.is_active)
        self.assertIsNone(member.archived_at)

    def test_non_super_admin_cannot_archive_or_view_recycle_bin(self):
        admin = self.make_staff(
            "ordinary@example.com",
            perms=["users.view"],
        )
        member = self.make_staff("protected@example.com")
        self.login_staff(admin)

        response = self.client.get("/dashboard/staff/recycle-bin/")
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            f"/dashboard/staff/{member.pk}/delete/"
        )
        self.assertEqual(response.status_code, 403)

        member.refresh_from_db()
        self.assertIsNone(member.archived_at)
        self.assertTrue(member.is_active)

    def test_super_admin_cannot_archive_self_or_another_super_admin(self):
        boss = self.make_staff("boss@example.com", super_admin=True)
        another_boss = self.make_staff(
            "anotherboss@example.com",
            super_admin=True,
        )
        self.login_staff(boss)

        response = self.client.post(
            f"/dashboard/staff/{boss.pk}/delete/"
        )
        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            f"/dashboard/staff/{another_boss.pk}/delete/"
        )
        self.assertEqual(response.status_code, 403)

        boss.refresh_from_db()
        another_boss.refresh_from_db()
        self.assertIsNone(boss.archived_at)
        self.assertIsNone(another_boss.archived_at)
        self.assertTrue(boss.is_active)
        self.assertTrue(another_boss.is_active)

    def test_archived_staff_cannot_be_edited(self):
        boss = self.make_staff("boss@example.com", super_admin=True)
        member = self.make_staff("edit-archived@example.com")
        original_name = member.full_name

        self.login_staff(boss)
        self.client.post(
            f"/dashboard/staff/{member.pk}/delete/"
        )

        response = self.client.post(
            f"/dashboard/staff/{member.pk}/",
            {
                "full_name": "Changed Name",
                "email": "changed@example.com",
                "phone": "0712345678",
            },
        )

        self.assertEqual(response.status_code, 404)
        member.refresh_from_db()
        self.assertEqual(member.full_name, original_name)
        self.assertEqual(member.email, "edit-archived@example.com")
        self.assertIsNotNone(member.archived_at)

    def test_archived_staff_password_cannot_be_reset(self):
        boss = self.make_staff("boss@example.com", super_admin=True)
        member = self.make_staff("password-archived@example.com")
        original_password = member.password

        self.login_staff(boss)
        self.client.post(
            f"/dashboard/staff/{member.pk}/delete/"
        )

        response = self.client.post(
            f"/dashboard/staff/{member.pk}/password/",
            {"password": "NewPassw0rd!x"},
        )

        self.assertEqual(response.status_code, 404)
        member.refresh_from_db()
        self.assertEqual(member.password, original_password)
        self.assertIsNotNone(member.archived_at)
