
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import (
    BarangaySettings,
    TreasuryOpeningBalance,
    TreasuryYearEndClosing,
)


class Command(BaseCommand):
    help = "Safely reset confirmed FY2026-FY2028 test fiscal-year records."

    def handle(self, *args, **options):
        settings = BarangaySettings.objects.first()

        if settings is None:
            raise CommandError("BarangaySettings record not found.")

        if TreasuryOpeningBalance.objects.filter(
            fiscal_year__in=[2026, 2027, 2028]
        ).exists():
            raise CommandError(
                "Unexpected opening balance found. Reset cancelled."
            )

        expected = [
            (2026, "APPROVED", Decimal("2090.00")),
            (2027, "APPROVED", Decimal("2090.00")),
        ]

        actual = list(
            TreasuryYearEndClosing.objects.filter(
                fiscal_year__in=[2026, 2027]
            ).values_list(
                "fiscal_year", "status", "ending_cash_on_hand"
            ).order_by("fiscal_year")
        )

        if actual != expected:
            raise CommandError(
                f"Closing records do not match expected test data: {actual}"
            )

        with transaction.atomic():
            TreasuryYearEndClosing.objects.filter(
                fiscal_year__in=[2026, 2027]
            ).delete()

            TreasuryOpeningBalance.objects.create(
                fiscal_year=2026,
                beginning_cash_on_hand=Decimal("0.00"),
                carried_forward_from=None,
                remarks="Initial FY2026 opening balance. Confirmed cash: PHP 0.00.",
                created_by=None,
            )

            settings.active_fiscal_year = 2026
            settings.save(update_fields=["active_fiscal_year"])

        self.stdout.write(self.style.SUCCESS(
            "Fiscal-year reset completed successfully."
        ))
        self.stdout.write("Active fiscal year: 2026")
        self.stdout.write("FY2026 opening balance: PHP 0.00")
        self.stdout.write("FY2026 and FY2027 test closings removed.")
        self.stdout.write(
            "Financial transactions and resident records were not targeted."
        )
