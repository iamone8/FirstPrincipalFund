from decimal import Decimal

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Currency",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=3, unique=True)),
                ("name", models.CharField(max_length=80)),
                ("symbol", models.CharField(max_length=8)),
                ("is_base_currency", models.BooleanField(default=False)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={
                "verbose_name_plural": "currencies",
                "ordering": ["code"],
            },
        ),
        migrations.CreateModel(
            name="Fund",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(default="First Principal Fund", max_length=160)),
                (
                    "monthly_contribution_amount",
                    models.DecimalField(decimal_places=2, default=Decimal("100.00"), max_digits=12),
                ),
                ("phase", models.CharField(default="Phase 1", max_length=40)),
                (
                    "current_month_status",
                    models.CharField(
                        choices=[
                            ("open", "Open"),
                            ("preparing_close", "Preparing Close"),
                            ("closed", "Closed"),
                        ],
                        default="open",
                        max_length=30,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "base_currency",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="funds",
                        to="fund.currency",
                    ),
                ),
            ],
            options={
                "ordering": ["name"],
            },
        ),
    ]
