
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0002_brand_description_brand_logo_product_sale_ends_at_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='product',
            name='image_url',
            field=models.URLField(blank=True, help_text='Paste a direct HTTPS image link. Optional if you upload an image.', max_length=1000, verbose_name='Online product image URL'),
        ),
    ]
