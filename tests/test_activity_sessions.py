import hashlib
from datetime import timedelta
from unittest.mock import patch

from django.contrib.sessions.middleware import SessionMiddleware
from django.core.cache import cache
from django.test import RequestFactory
from django.utils import timezone

from apps.core.activity import (
    HEARTBEAT_INTERVAL_SECONDS,
    end_activity_session,
    start_activity_session,
    touch_activity_session,
)
from apps.core.models import ActiveSession

from .helpers import Base


class ActivitySessionTests(Base):
    def setUp(self):
        super().setUp()
        self.factory = RequestFactory()
        self.user = self.make_customer()
        self.other_user = self.make_customer(
            email="other@example.com",
            phone="0799000111",
        )

    def make_request(self, user=None, path="/"):
        request = self.factory.get(
            path,
            HTTP_USER_AGENT="Activity Session Test",
            REMOTE_ADDR="127.0.0.1",
        )

        middleware = SessionMiddleware(lambda request: None)
        middleware.process_request(request)
        request.user = user
        return request

    def test_start_activity_session_for_authenticated_user(self):
        request = self.make_request(self.user)

        record = start_activity_session(
            request,
            self.user,
            ActiveSession.Workspace.CUSTOMER,
        )

        self.assertIsNotNone(record)
        self.assertEqual(record.user, self.user)
        self.assertEqual(
            record.workspace,
            ActiveSession.Workspace.CUSTOMER,
        )
        self.assertTrue(record.is_active)
        self.assertEqual(record.ip_address, "127.0.0.1")
        self.assertEqual(
            record.user_agent,
            "Activity Session Test",
        )
        self.assertEqual(len(record.session_key_hash), 64)
        self.assertNotEqual(
            record.session_key_hash,
            request.session.session_key,
        )

    def test_start_rejects_unauthenticated_user(self):
        request = self.make_request()

        record = start_activity_session(
            request,
            request.user,
            ActiveSession.Workspace.CUSTOMER,
        )

        self.assertIsNone(record)
        self.assertEqual(ActiveSession.objects.count(), 0)

    def test_start_rejects_invalid_workspace(self):
        request = self.make_request(self.user)

        with self.assertRaises(ValueError):
            start_activity_session(
                request,
                self.user,
                "invalid-workspace",
            )

        self.assertEqual(ActiveSession.objects.count(), 0)

    def test_heartbeat_updates_last_seen_and_enforces_throttle(self):
        request = self.make_request(self.user)
        record = start_activity_session(
            request,
            self.user,
            ActiveSession.Workspace.CUSTOMER,
        )

        old_time = timezone.now() - timedelta(minutes=5)
        ActiveSession.objects.filter(pk=record.pk).update(
            last_seen=old_time,
        )

        self.assertTrue(touch_activity_session(request))

        record.refresh_from_db()
        self.assertGreater(record.last_seen, old_time)

        updated_time = record.last_seen

        self.assertFalse(touch_activity_session(request))

        record.refresh_from_db()
        self.assertEqual(record.last_seen, updated_time)
        self.assertEqual(HEARTBEAT_INTERVAL_SECONDS, 60)

    def test_heartbeat_does_not_update_another_users_session(self):
        request = self.make_request(self.user)
        record = start_activity_session(
            request,
            self.user,
            ActiveSession.Workspace.CUSTOMER,
        )

        old_time = timezone.now() - timedelta(minutes=5)
        ActiveSession.objects.filter(pk=record.pk).update(
            last_seen=old_time,
        )

        request.user = self.other_user

        self.assertFalse(touch_activity_session(request))

        record.refresh_from_db()
        self.assertEqual(record.last_seen, old_time)

    def test_logout_closes_session_without_creating_new_session_key(self):
        request = self.make_request(self.user)
        record = start_activity_session(
            request,
            self.user,
            ActiveSession.Workspace.CUSTOMER,
        )

        session_hash = record.session_key_hash

        self.assertTrue(end_activity_session(request))

        record.refresh_from_db()
        self.assertFalse(record.is_active)
        self.assertIsNotNone(record.logged_out_at)
        self.assertGreaterEqual(
            record.last_seen,
            record.login_at,
        )

        self.assertFalse(end_activity_session(request))

        empty_request = self.make_request(self.user)
        self.assertIsNone(empty_request.session.session_key)
        self.assertFalse(end_activity_session(empty_request))
        self.assertIsNone(empty_request.session.session_key)

        self.assertEqual(
            record.session_key_hash,
            session_hash,
        )

    def test_heartbeat_failure_clears_cache_lock(self):
        request = self.make_request(self.user)
        record = start_activity_session(
            request,
            self.user,
            ActiveSession.Workspace.CUSTOMER,
        )

        session_hash = record.session_key_hash
        cache_key = f"activity:heartbeat:{session_hash}"

        with patch(
            "apps.core.activity.ActiveSession.objects.filter"
        ) as mock_filter:
            mock_filter.return_value.update.side_effect = RuntimeError(
                "Simulated database failure"
            )

            with self.assertRaises(RuntimeError):
                touch_activity_session(request)

        self.assertIsNone(cache.get(cache_key))
