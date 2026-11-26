from apps.accounts.models import Permission, Role

from .helpers import Base


class PermissionTests(Base):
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
        r = self.client.post("/staff/login/", {"identifier": "a@example.com", "password": "Str0ngPass!"})
        self.assertContains(r, "Wrong email or password")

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
