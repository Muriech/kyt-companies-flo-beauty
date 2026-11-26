from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    name = "apps.accounts"

    def ready(self):
        from .permissions import sync_permissions_and_roles
        post_migrate.connect(sync_permissions_and_roles, sender=self)
