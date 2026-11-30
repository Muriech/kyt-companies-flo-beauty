
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('salon', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='salonmembership',
            name='is_salon_super_admin',
            field=models.BooleanField(default=False),
        ),
        migrations.AddIndex(
            model_name='salonmembership',
            index=models.Index(fields=['salon', 'is_salon_super_admin', 'is_active'], name='salon_admin_active_idx'),
        ),
    ]
