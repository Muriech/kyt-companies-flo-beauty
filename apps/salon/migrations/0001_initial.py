
import apps.catalog.validators
import django.db.models.deletion
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SalonPermission',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(max_length=100, unique=True)),
                ('label', models.CharField(max_length=150)),
                ('group', models.CharField(max_length=80)),
            ],
            options={
                'ordering': ['group', 'label'],
            },
        ),
        migrations.CreateModel(
            name='SalonProfile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(default='FLO Salon', max_length=150)),
                ('slug', models.SlugField(blank=True, max_length=160, unique=True)),
                ('tagline', models.CharField(blank=True, max_length=200)),
                ('description', models.TextField(blank=True)),
                ('address', models.CharField(default='City View Building, Second Floor, Ngara', max_length=255)),
                ('city', models.CharField(default='Nairobi', max_length=100)),
                ('country', models.CharField(default='Kenya', max_length=100)),
                ('phone', models.CharField(default='+254 722 691 787', max_length=30)),
                ('whatsapp_number', models.CharField(default='+254722691787', max_length=30)),
                ('email', models.EmailField(blank=True, max_length=254)),
                ('logo', models.ImageField(blank=True, upload_to='salon/logos/', validators=[apps.catalog.validators.validate_product_image])),
                ('cover_image', models.ImageField(blank=True, upload_to='salon/covers/', validators=[apps.catalog.validators.validate_product_image])),
                ('website_url', models.URLField(blank=True)),
                ('instagram_url', models.URLField(blank=True)),
                ('facebook_url', models.URLField(blank=True)),
                ('tiktok_url', models.URLField(blank=True)),
                ('opening_hours', models.JSONField(blank=True, default=dict)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Salon profile',
                'verbose_name_plural': 'Salon profiles',
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='SalonRole',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100)),
                ('description', models.TextField(blank=True)),
                ('is_system', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('permissions', models.ManyToManyField(blank=True, related_name='roles', to='salon.salonpermission')),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='roles', to='salon.salonprofile')),
            ],
            options={
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='SalonMembership',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('is_active', models.BooleanField(default=True)),
                ('joined_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='salon_memberships', to=settings.AUTH_USER_MODEL)),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='memberships', to='salon.salonprofile')),
                ('role', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='memberships', to='salon.salonrole')),
            ],
            options={
                'ordering': ['-joined_at'],
            },
        ),
        migrations.CreateModel(
            name='SalonService',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=160)),
                ('slug', models.SlugField(blank=True, max_length=180)),
                ('category', models.CharField(choices=[('dreadlocks', 'Dreadlocks'), ('braids', 'Braids and Plaiting'), ('natural_hair', 'Natural Hair'), ('wigs', 'Wigs'), ('treatments', 'Hair Treatments'), ('nails', 'Nails'), ('makeup', 'Makeup'), ('styling', 'Hair Styling'), ('other', 'Other Beauty Services')], default='other', max_length=30)),
                ('description', models.TextField(blank=True)),
                ('price_from', models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=10)),
                ('price_to', models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ('duration_minutes', models.PositiveIntegerField(blank=True, null=True)),
                ('image', models.ImageField(blank=True, upload_to='salon/services/', validators=[apps.catalog.validators.validate_product_image])),
                ('is_active', models.BooleanField(default=True)),
                ('is_featured', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='services', to='salon.salonprofile')),
            ],
            options={
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='Hairstyle',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=180)),
                ('slug', models.SlugField(blank=True, max_length=200)),
                ('description', models.TextField(blank=True)),
                ('image', models.ImageField(upload_to='salon/hairstyles/%Y/%m/', validators=[apps.catalog.validators.validate_product_image])),
                ('price', models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ('duration_minutes', models.PositiveIntegerField(blank=True, null=True)),
                ('is_featured', models.BooleanField(default=False)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='hairstyles', to='salon.salonprofile')),
                ('service', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hairstyles', to='salon.salonservice')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='GalleryImage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('image', models.ImageField(upload_to='salon/gallery/%Y/%m/', validators=[apps.catalog.validators.validate_product_image])),
                ('caption', models.CharField(blank=True, max_length=200)),
                ('position', models.PositiveIntegerField(default=0)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('hairstyle', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='gallery_images', to='salon.hairstyle')),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='gallery', to='salon.salonprofile')),
                ('service', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='gallery_images', to='salon.salonservice')),
            ],
            options={
                'ordering': ['position', '-created_at'],
            },
        ),
        migrations.CreateModel(
            name='SalonActivity',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('event_type', models.CharField(choices=[('page_view', 'Page view'), ('service_view', 'Service view'), ('hairstyle_view', 'Hairstyle view'), ('promotion_view', 'Promotion view'), ('whatsapp_click', 'WhatsApp click'), ('phone_click', 'Phone click'), ('review_submitted', 'Review submitted')], max_length=30)),
                ('page_path', models.CharField(blank=True, max_length=500)),
                ('metadata', models.JSONField(blank=True, default=dict)),
                ('ip_address', models.GenericIPAddressField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='salon_activities', to=settings.AUTH_USER_MODEL)),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='activities', to='salon.salonprofile')),
            ],
            options={
                'ordering': ['-created_at'],
                'indexes': [models.Index(fields=['salon', 'event_type', 'created_at'], name='salon_salon_salon_i_10135b_idx'), models.Index(fields=['salon', 'created_at'], name='salon_salon_salon_i_54f13c_idx')],
            },
        ),
        migrations.CreateModel(
            name='Promotion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=180)),
                ('slug', models.SlugField(blank=True, max_length=200)),
                ('description', models.TextField(blank=True)),
                ('image', models.ImageField(blank=True, upload_to='salon/promotions/', validators=[apps.catalog.validators.validate_product_image])),
                ('discount_type', models.CharField(choices=[('percent', 'Percentage'), ('fixed', 'Fixed amount (KSh)')], default='percent', max_length=10)),
                ('discount_value', models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=10)),
                ('starts_at', models.DateTimeField()),
                ('ends_at', models.DateTimeField()),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='promotions', to='salon.salonprofile')),
            ],
            options={
                'ordering': ['-starts_at'],
                'constraints': [models.UniqueConstraint(fields=('salon', 'slug'), name='salon_promo_slug_uniq'), models.CheckConstraint(condition=models.Q(('discount_value__gte', 0)), name='salon_promo_value_nonneg'), models.CheckConstraint(condition=models.Q(models.Q(('discount_type', 'percent'), _negated=True), ('discount_value__lte', 100), _connector='OR'), name='salon_promo_percent_max'), models.CheckConstraint(condition=models.Q(('ends_at__gte', models.F('starts_at'))), name='salon_promo_dates_valid')],
            },
        ),
        migrations.CreateModel(
            name='CustomerReview',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('customer_name', models.CharField(max_length=150)),
                ('email', models.EmailField(blank=True, max_length=254)),
                ('rating', models.PositiveSmallIntegerField()),
                ('comment', models.TextField(max_length=2000)),
                ('status', models.CharField(choices=[('pending', 'Waiting for approval'), ('published', 'Published'), ('hidden', 'Hidden')], default='pending', max_length=12)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='salon_reviews', to=settings.AUTH_USER_MODEL)),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='reviews', to='salon.salonprofile')),
            ],
            options={
                'ordering': ['-created_at'],
                'constraints': [models.CheckConstraint(condition=models.Q(('rating__gte', 1), ('rating__lte', 5)), name='salon_review_rating_valid'), models.UniqueConstraint(condition=models.Q(('user__isnull', False)), fields=('salon', 'user'), name='salon_user_review_uniq')],
            },
        ),
        migrations.AddConstraint(
            model_name='salonrole',
            constraint=models.UniqueConstraint(fields=('salon', 'name'), name='salon_role_name_uniq'),
        ),
        migrations.AddIndex(
            model_name='salonmembership',
            index=models.Index(fields=['salon', 'is_active'], name='salon_salon_salon_i_200358_idx'),
        ),
        migrations.AddIndex(
            model_name='salonmembership',
            index=models.Index(fields=['user', 'is_active'], name='salon_salon_user_id_36fec9_idx'),
        ),
        migrations.AddConstraint(
            model_name='salonmembership',
            constraint=models.UniqueConstraint(fields=('salon', 'user'), name='salon_user_member_uniq'),
        ),
        migrations.AddConstraint(
            model_name='salonservice',
            constraint=models.UniqueConstraint(fields=('salon', 'slug'), name='salon_service_slug_uniq'),
        ),
        migrations.AddConstraint(
            model_name='salonservice',
            constraint=models.CheckConstraint(condition=models.Q(('price_from__gte', 0)), name='salon_service_price_nonneg'),
        ),
        migrations.AddConstraint(
            model_name='salonservice',
            constraint=models.CheckConstraint(condition=models.Q(('price_to__isnull', True), ('price_to__gte', 0), _connector='OR'), name='salon_service_price_to_nonneg'),
        ),
        migrations.AddConstraint(
            model_name='salonservice',
            constraint=models.CheckConstraint(condition=models.Q(('price_to__isnull', True), ('price_to__gte', models.F('price_from')), _connector='OR'), name='salon_service_price_range_valid'),
        ),
        migrations.AddConstraint(
            model_name='hairstyle',
            constraint=models.UniqueConstraint(fields=('salon', 'slug'), name='salon_hairstyle_slug_uniq'),
        ),
        migrations.AddConstraint(
            model_name='hairstyle',
            constraint=models.CheckConstraint(condition=models.Q(('price__isnull', True), ('price__gte', 0), _connector='OR'), name='salon_hairstyle_price_nonneg'),
        ),
    ]
