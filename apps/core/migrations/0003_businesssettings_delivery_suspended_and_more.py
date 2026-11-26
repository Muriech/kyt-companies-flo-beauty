
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_article_banner_subscriber_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='businesssettings',
            name='delivery_suspended',
            field=models.BooleanField(default=False, help_text='Temporarily stop customers from placing new delivery orders.'),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='delivery_suspension_reason',
            field=models.TextField(blank=True, help_text='Reason displayed to customers when delivery is suspended.'),
        ),
    ]
