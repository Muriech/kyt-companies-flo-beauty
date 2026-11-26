
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0005_contentpage_beauty_philosophy_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='businesssettings',
            name='business_name',
            field=models.CharField(default='KyT COMPANIES', max_length=120),
        ),
    ]
