
from django.db import migrations, models


def populate_cash_reference_numbers(apps, schema_editor):
    CashManagement = apps.get_model("core", "CashManagement")

    entries = CashManagement.objects.all().order_by(
        "transaction_date",
        "id",
    )

    counters = {}

    prefixes = {
        "BANK_DEPOSIT": "DEP",
        "CASH_DEDUCTION": "CDT",
    }

    for entry in entries:
        year = entry.transaction_date.year
        prefix = prefixes.get(entry.transaction_type, "CME")

        key = (entry.transaction_type, year)
        counters[key] = counters.get(key, 0) + 1

        automatic_reference = (
            f"{prefix}-{year}-{counters[key]:04d}"
        )

        # Preserve the previous manually entered reference.
        external_reference = (
            entry.reference_number_external
            or entry.reference_number
            or ""
        )

        CashManagement.objects.filter(
            pk=entry.pk
        ).update(
            reference_number=automatic_reference,
            reference_number_external=external_reference,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0015_financialtransaction_reference_number"),
    ]

    operations = [
        migrations.AddField(
            model_name="cashmanagement",
            name="reference_number_external",
            field=models.CharField(
                max_length=100,
                blank=True,
                verbose_name="External Reference Number",
            ),
        ),

        migrations.RunPython(
            populate_cash_reference_numbers,
            migrations.RunPython.noop,
        ),

        migrations.AlterField(
            model_name="cashmanagement",
            name="reference_number",
            field=models.CharField(
                max_length=30,
                blank=True,
                editable=False,
                db_index=True,
                unique=False,
            ),
        ),

        migrations.AlterField(
            model_name="cashmanagement",
            name="reference_number",
            field=models.CharField(
                max_length=30,
                blank=True,
                editable=False,
                db_index=True,
                unique=True,
            ),
        ),
    ]
