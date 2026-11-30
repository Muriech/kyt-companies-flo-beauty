
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0003_deliverydestination_order_delivery_destination_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='customer_received_at',
            field=models.DateTimeField(blank=True, help_text='When the customer confirmed receipt of the order.', null=True),
        ),
        migrations.AddField(
            model_name='order',
            name='delivery_message',
            field=models.CharField(blank=True, help_text='Customer-facing delivery update from staff.', max_length=500),
        ),
        migrations.AddField(
            model_name='order',
            name='estimated_delivery',
            field=models.CharField(blank=True, help_text='Staff-entered customer-facing delivery estimate.', max_length=120),
        ),
    ]
