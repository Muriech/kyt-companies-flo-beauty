
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0003_businesssettings_delivery_suspended_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='businesssettings',
            name='accent_color',
            field=models.CharField(default='#c0396b', max_length=7),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='background_color',
            field=models.CharField(default='#fbf6f3', max_length=7),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='categories_heading',
            field=models.CharField(default='Shop by category', max_length=100),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='favicon',
            field=models.ImageField(blank=True, help_text='Small browser tab icon.', upload_to='branding/'),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='featured_heading',
            field=models.CharField(default='Featured', max_length=100),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='footer_color',
            field=models.CharField(default='#4a1942', max_length=7),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='hero_button_text',
            field=models.CharField(default='Shop now', max_length=60),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='hero_image',
            field=models.ImageField(blank=True, help_text='Optional background image for the homepage hero.', upload_to='branding/'),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='hero_secondary_button_text',
            field=models.CharField(default='Wholesale deals', max_length=60),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='highlight_1_text',
            field=models.CharField(default='Or collect free from our CBD shop', max_length=180),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='highlight_1_title',
            field=models.CharField(default='Free delivery in Nairobi', max_length=100),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='highlight_2_text',
            field=models.CharField(default='Secure prompt straight to your phone', max_length=180),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='highlight_2_title',
            field=models.CharField(default='Pay with M-Pesa', max_length=100),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='highlight_3_text',
            field=models.CharField(default='Better prices when you buy in bulk', max_length=180),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='highlight_3_title',
            field=models.CharField(default='Wholesale & retail', max_length=100),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='location_bar_text',
            field=models.CharField(default='Kimathi House, Nairobi CBD · Shops 27 & 28', max_length=200),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='logo',
            field=models.ImageField(blank=True, help_text='Business logo displayed on the website.', upload_to='branding/'),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='newest_heading',
            field=models.CharField(default='New arrivals', max_length=100),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='newsletter_button_text',
            field=models.CharField(default='Subscribe', max_length=50),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='newsletter_heading',
            field=models.CharField(default='Get beauty tips and offers', max_length=120),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='newsletter_text',
            field=models.CharField(default='Join our mailing list. Unsubscribe any time.', max_length=200),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='primary_color',
            field=models.CharField(default='#4a1942', max_length=7),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='recent_heading',
            field=models.CharField(default='Recently viewed', max_length=100),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='sale_badge_text',
            field=models.CharField(default='Limited time', max_length=60),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='sale_heading',
            field=models.CharField(default='On sale', max_length=100),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='sale_link_text',
            field=models.CharField(default='See all deals', max_length=60),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_business_phone_in_header',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_categories',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_featured_section',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_hero',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_hero_buttons',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_highlights',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_location_bar',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_newest_section',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_newsletter',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_recent_section',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_sale_section',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_social_links',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_whatsapp_button',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='show_wholesale_section',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='text_color',
            field=models.CharField(default='#2b2230', max_length=7),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='wholesale_heading',
            field=models.CharField(default='Wholesale deals', max_length=100),
        ),
        migrations.AddField(
            model_name='businesssettings',
            name='wholesale_link_text',
            field=models.CharField(default='See all', max_length=60),
        ),
    ]
