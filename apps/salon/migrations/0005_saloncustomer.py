
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('salon', '0004_salonadmincredential'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SalonCustomer',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('full_name', models.CharField(max_length=150)),
                ('phone', models.CharField(max_length=30)),
                ('email', models.EmailField(blank=True, max_length=254)),
                ('notes', models.TextField(blank=True, help_text='Private notes for FLO Salon administrators.')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='salon_customers_added', to=settings.AUTH_USER_MODEL)),
                ('preferred_hairstyles', models.ManyToManyField(blank=True, related_name='preferred_by_customers', to='salon.hairstyle')),
                ('preferred_services', models.ManyToManyField(blank=True, related_name='preferred_by_customers', to='salon.salonservice')),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='customers', to='salon.salonprofile')),
            ],
            options={
                'ordering': ['full_name'],
                'indexes': [models.Index(fields=['salon', 'full_name'], name='salon_salon_salon_i_bf9e40_idx'), models.Index(fields=['salon', 'phone'], name='salon_salon_salon_i_9cec9a_idx')],
                'constraints': [models.UniqueConstraint(fields=('salon', 'phone'), name='salon_customer_phone_uniq')],
            },
        ),
    ]
