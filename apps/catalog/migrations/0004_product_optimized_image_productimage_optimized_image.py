
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0003_product_image_url'),
    ]

    operations = [
        migrations.AddField(
            model_name='product',
            name='optimized_image',
            field=models.ImageField(blank=True, upload_to='products/optimized/'),
        ),
        migrations.AddField(
            model_name='productimage',
            name='optimized_image',
            field=models.ImageField(blank=True, upload_to='products/optimized/'),
        ),
    ]
