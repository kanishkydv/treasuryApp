# Generated migration for Order + YieldSnapshot.
import django.db.models.deletion
import liquidity.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Order',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('order_id', models.CharField(default=liquidity.models._new_order_id, editable=False, max_length=32, unique=True)),
                ('tenor', models.CharField(
                    choices=[
                        ('1M', '1 Month'), ('3M', '3 Month'), ('6M', '6 Month'),
                        ('1Y', '1 Year'), ('2Y', '2 Year'), ('3Y', '3 Year'),
                        ('5Y', '5 Year'), ('7Y', '7 Year'), ('10Y', '10 Year'),
                        ('20Y', '20 Year'), ('30Y', '30 Year'),
                    ],
                    max_length=4,
                )),
                ('security_type', models.CharField(
                    choices=[
                        ('BILL', 'Treasury Bill'),
                        ('NOTE', 'Treasury Note'),
                        ('BOND', 'Treasury Bond'),
                    ],
                    help_text='Treasury Bill, Note, or Bond.',
                    max_length=8,
                )),
                ('amount', models.DecimalField(decimal_places=2, max_digits=18)),
                ('yield_locked', models.DecimalField(
                    decimal_places=4, max_digits=6,
                    help_text='Yield (%) snapshotted at order time.',
                )),
                ('status', models.CharField(
                    choices=[
                        ('PENDING', 'Pending'),
                        ('FILLED', 'Filled'),
                        ('SETTLED', 'Settled'),
                        ('REJECTED', 'Rejected'),
                    ],
                    default='PENDING',
                    max_length=16,
                )),
                ('submitted_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='orders',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={'ordering': ['-submitted_at']},
        ),
        migrations.AddIndex(
            model_name='order',
            index=models.Index(fields=['-submitted_at'], name='liquidity_o_submitt_b1a8a3_idx'),
        ),
        migrations.AddIndex(
            model_name='order',
            index=models.Index(fields=['user', '-submitted_at'], name='liquidity_o_user_id_d04532_idx'),
        ),

        migrations.CreateModel(
            name='YieldSnapshot',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date', models.DateField(unique=True)),
                ('source', models.CharField(default='treasury.gov', max_length=32)),
                ('yields', models.JSONField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'ordering': ['-date']},
        ),
        migrations.AddIndex(
            model_name='yieldsnapshot',
            index=models.Index(fields=['-date'], name='liquidity_y_date_a37c11_idx'),
        ),
    ]
