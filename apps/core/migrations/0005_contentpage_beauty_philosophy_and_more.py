
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0004_businesssettings_accent_color_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='contentpage',
            name='beauty_philosophy',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='contentpage',
            name='closing_message',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='contentpage',
            name='core_values',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='contentpage',
            name='hero_image',
            field=models.ImageField(blank=True, upload_to='about/'),
        ),
        migrations.AddField(
            model_name='contentpage',
            name='introduction',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='contentpage',
            name='mission',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='contentpage',
            name='our_story',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='contentpage',
            name='story_image',
            field=models.ImageField(blank=True, upload_to='about/'),
        ),
        migrations.AddField(
            model_name='contentpage',
            name='vision',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='contentpage',
            name='who_we_are',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='contentpage',
            name='why_choose_us',
            field=models.TextField(blank=True),
        ),
        migrations.AlterField(
            model_name='businesssettings',
            name='address',
            field=models.TextField(default='Kimathi House, Nairobi CBD, Second Floor, Shops 27 and 28, Nairobi, Kenya'),
        ),
        migrations.AlterField(
            model_name='businesssettings',
            name='business_name',
            field=models.CharField(default='MURIECH WHOLESALE & RETAIL', max_length=120),
        ),
    ]
