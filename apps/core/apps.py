from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _seed(sender, **kwargs):
    from django.core.management import call_command
    call_command("seed_defaults", verbosity=0)


class CoreConfig(AppConfig):
    name = "apps.core"

    def ready(self):
        post_migrate.connect(_seed, sender=self)
