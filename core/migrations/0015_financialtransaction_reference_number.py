
from django.db import migrations, models


def populate_reference_numbers(apps, schema_editor):
    FinancialTransaction = apps.get_model(
        "core",
        "FinancialTransaction"
    )

    transactions = FinancialTransaction.objects.all().order_by(
        "transaction_date",
        "id"
    )

    counters = {}

    for transaction in transactions:
        year = transaction.transaction_date.year

        prefixes = {
            "COLLECTION": "COL",
            "DISBURSEMENT": "DIS",
            "ADJUSTMENT": "ADJ",
        }

        prefix = prefixes.get(transaction.kind, "TXN")
        key = (transaction.kind, year)

        counters[key] = counters.get(key, 0) + 1

        reference_number = (
            f"{prefix}-{year}-{counters[key]:04d}"
        )

        FinancialTransaction.objects.filter(
            pk=transaction.pk
        ).update(
            reference_number=reference_number
        )


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0014_financialtransaction_collection_category"),
    ]

    operations = [
        migrations.AddField(
            model_name="financialtransaction",
            name="reference_number",
            field=models.CharField(
                max_length=30,
                blank=True,
                editable=False,
                db_index=True,
                unique=False,
            ),
        ),

        migrations.RunPython(
            populate_reference_numbers,
            migrations.RunPython.noop,
        ),

        migrations.AlterField(
            model_name="financialtransaction",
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
