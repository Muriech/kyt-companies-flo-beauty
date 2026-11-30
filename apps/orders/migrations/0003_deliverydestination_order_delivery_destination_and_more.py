
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0002_order_ambassador'),
    ]

    operations = [
        migrations.CreateModel(
            name='DeliveryDestination',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=120, unique=True)),
                ('county_aliases', models.TextField(blank=True, help_text='Enter one county name or alias per line. Used for county-wide destinations.')),
                ('town_aliases', models.TextField(blank=True, help_text='Enter one town name or alias per line. Matching is exact, not partial.')),
                ('is_county_wide', models.BooleanField(default=False, help_text='Apply this destination to the listed counties.')),
                ('min_fee', models.DecimalField(decimal_places=2, max_digits=10, verbose_name='Suggested minimum fee (KES)')),
                ('max_fee', models.DecimalField(decimal_places=2, max_digits=10, verbose_name='Suggested maximum fee (KES)')),
                ('customer_fee', models.DecimalField(decimal_places=2, max_digits=10, verbose_name='Actual customer delivery fee (KES)')),
                ('is_active', models.BooleanField(default=True)),
                ('is_suspended', models.BooleanField(default=False)),
                ('suspension_reason', models.TextField(blank=True)),
                ('is_fallback', models.BooleanField(default=False, help_text='Use this tariff for destinations without another matching zone.')),
                ('sort_order', models.PositiveIntegerField(default=0)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Delivery destination',
                'verbose_name_plural': 'Delivery destinations',
                'ordering': ['sort_order', 'name'],
            },
        ),
        migrations.AddField(
            model_name='order',
            name='delivery_destination',
            field=models.CharField(blank=True, help_text='Snapshot of the destination tariff used when the order was placed.', max_length=120),
        ),
        migrations.AlterField(
            model_name='orderitem',
            name='product_name',
            field=models.CharField(help_text='Product name snapshot, so history survives product edits.', max_length=250),
        ),
    ]
