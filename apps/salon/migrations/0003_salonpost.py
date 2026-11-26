
import apps.catalog.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('salon', '0002_salonmembership_is_salon_super_admin_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SalonPost',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=200)),
                ('slug', models.SlugField(blank=True, max_length=220)),
                ('category', models.CharField(choices=[('beauty_tips', 'Beauty Tips'), ('announcements', 'Announcements'), ('promotions', 'Promotions'), ('news', 'News')], default='beauty_tips', max_length=20)),
                ('excerpt', models.CharField(blank=True, max_length=400)),
                ('body', models.TextField()),
                ('cover_image', models.ImageField(blank=True, upload_to='salon/posts/', validators=[apps.catalog.validators.validate_product_image])),
                ('status', models.CharField(choices=[('draft', 'Draft'), ('published', 'Published'), ('unpublished', 'Unpublished')], default='draft', max_length=12)),
                ('is_featured', models.BooleanField(default=False)),
                ('published_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('author', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='salon_website_posts', to=settings.AUTH_USER_MODEL)),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='website_posts', to='salon.salonprofile')),
            ],
            options={
                'ordering': ['-published_at', '-created_at'],
                'indexes': [models.Index(fields=['salon', 'status', 'published_at'], name='salon_salon_salon_i_a053a7_idx'), models.Index(fields=['salon', 'category', 'status'], name='salon_salon_salon_i_14019a_idx')],
                'constraints': [models.UniqueConstraint(fields=('salon', 'slug'), name='salon_post_slug_uniq')],
            },
        ),
    ]
