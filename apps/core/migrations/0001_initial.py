
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='BusinessSettings',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('business_name', models.CharField(default='FLO BEAUTY WHOLESALE & RETAIL', max_length=120)),
                ('tagline', models.CharField(blank=True, default='Beauty products for wholesale and retail customers', max_length=200)),
                ('address', models.TextField(default='Kimathi House, Nairobi CBD, Second Floor, Shop Numbers 27 and 28, Nairobi, Kenya')),
                ('phone', models.CharField(blank=True, max_length=30)),
                ('email', models.EmailField(blank=True, max_length=254)),
                ('opening_hours', models.CharField(blank=True, max_length=200)),
                ('currency', models.CharField(default='KES', max_length=5)),
                ('tax_percent', models.DecimalField(decimal_places=2, default=0, help_text='VAT/tax added to orders. Leave 0 if prices already include tax or you charge none.', max_digits=5)),
                ('free_delivery_county', models.CharField(default='Nairobi', max_length=60)),
                ('shop_latitude', models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ('shop_longitude', models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ('hero_title', models.CharField(default='Beauty, delivered.', max_length=160)),
                ('hero_subtitle', models.CharField(blank=True, default='Shop wholesale and retail beauty products from our Nairobi store.', max_length=300)),
                ('facebook_url', models.URLField(blank=True)),
                ('instagram_url', models.URLField(blank=True)),
                ('tiktok_url', models.URLField(blank=True)),
                ('whatsapp_number', models.CharField(blank=True, help_text='International format, e.g. 254712345678', max_length=30)),
                ('low_stock_alert_email', models.EmailField(blank=True, max_length=254)),
                ('ai_enabled', models.BooleanField(default=True)),
                ('cod_enabled', models.BooleanField(default=False, verbose_name='Allow cash on delivery / pay at shop')),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name_plural': 'Business settings',
            },
        ),
        migrations.CreateModel(
            name='ContentPage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('slug', models.SlugField(unique=True)),
                ('title', models.CharField(max_length=150)),
                ('body', models.TextField(help_text='Plain text. Blank lines start a new paragraph.')),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name='AuditLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('user_label', models.CharField(blank=True, max_length=200)),
                ('action', models.CharField(db_index=True, max_length=80)),
                ('object_type', models.CharField(blank=True, max_length=80)),
                ('object_id', models.CharField(blank=True, max_length=64)),
                ('object_label', models.CharField(blank=True, max_length=200)),
                ('ip_address', models.GenericIPAddressField(blank=True, null=True)),
                ('metadata', models.JSONField(blank=True, default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='Notification',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=160)),
                ('message', models.TextField(blank=True)),
                ('link', models.CharField(blank=True, max_length=300)),
                ('is_read', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='notifications', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at'],
                'indexes': [models.Index(fields=['user', 'is_read'], name='core_notifi_user_id_cb8f07_idx')],
            },
        ),
    ]
