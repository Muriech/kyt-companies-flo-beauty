
import django.db.models.deletion
import django.utils.timezone
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('salon', '0005_saloncustomer'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SalonVisit',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('visit_date', models.DateField(db_index=True, default=django.utils.timezone.localdate)),
                ('amount_charged', models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=12)),
                ('amount_paid', models.DecimalField(decimal_places=2, default=Decimal('0.00'), max_digits=12)),
                ('payment_status', models.CharField(choices=[('unpaid', 'Unpaid'), ('pending', 'Pending Verification'), ('partial', 'Partially Paid'), ('paid', 'Paid')], db_index=True, default='unpaid', max_length=20)),
                ('payment_method', models.CharField(choices=[('mpesa', 'M-Pesa'), ('cash', 'Cash'), ('card', 'Card'), ('bank', 'Bank Transfer'), ('other', 'Other')], default='other', max_length=20)),
                ('payment_reference', models.CharField(blank=True, max_length=60)),
                ('payment_verified', models.BooleanField(default=False)),
                ('verified_at', models.DateTimeField(blank=True, null=True)),
                ('notes', models.TextField(blank=True, help_text="Private notes about this customer's salon visit.")),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='salon_visits_recorded', to=settings.AUTH_USER_MODEL)),
                ('customer', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='visits', to='salon.saloncustomer')),
                ('hairstyles', models.ManyToManyField(blank=True, related_name='customer_visits', to='salon.hairstyle')),
                ('salon', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='visits', to='salon.salonprofile')),
                ('services', models.ManyToManyField(blank=True, related_name='customer_visits', to='salon.salonservice')),
                ('verified_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='salon_visit_payments_verified', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-visit_date', '-created_at'],
                'indexes': [models.Index(fields=['salon', 'visit_date'], name='salon_salon_salon_i_2338b0_idx'), models.Index(fields=['customer', 'visit_date'], name='salon_salon_custome_8618a4_idx')],
                'constraints': [models.CheckConstraint(condition=models.Q(('amount_charged__gte', 0)), name='salon_visit_charge_nonnegative'), models.CheckConstraint(condition=models.Q(('amount_paid__gte', 0)), name='salon_visit_paid_nonnegative'), models.CheckConstraint(condition=models.Q(('amount_paid__lte', models.F('amount_charged'))), name='salon_visit_paid_not_overcharged')],
            },
        ),
    ]
