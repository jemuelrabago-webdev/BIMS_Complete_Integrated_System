from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from core.fiscal_year import get_fiscal_year_activation_error
from core.models import (
    BarangaySettings,
    TreasuryOpeningBalance,
    TreasuryYearEndClosing,
)


class _RollbackSimulation(Exception):
    pass


class Command(BaseCommand):
    help = (
        "Simulate next-year closing and opening-balance validation, then "
        "roll back all temporary records."
    )

    def handle(self, *args, **options):
        if connection.vendor != "sqlite":
            raise CommandError(
                "Fiscal-year simulation is restricted to the local SQLite database."
            )

        settings_obj = BarangaySettings.objects.filter(pk=1).first()
        if not settings_obj:
            raise CommandError("BarangaySettings record not found.")

        previous_year = settings_obj.active_fiscal_year
        next_year = previous_year + 1
        if TreasuryYearEndClosing.objects.filter(
            fiscal_year=previous_year
        ).exists():
            raise CommandError(
                f"FY {previous_year} already has a closing record; "
                "simulation cancelled to protect existing records."
            )
        if TreasuryOpeningBalance.objects.filter(fiscal_year=next_year).exists():
            raise CommandError(
                f"FY {next_year} already has an opening balance; "
                "simulation cancelled to protect existing records."
            )

        try:
            with transaction.atomic():
                TreasuryYearEndClosing.objects.create(
                    fiscal_year=previous_year,
                    beginning_cash_on_hand=Decimal("0.00"),
                    ending_cash_on_hand=Decimal("1234.56"),
                    status="APPROVED",
                    remarks="Temporary fiscal transition simulation.",
                )
                TreasuryOpeningBalance.objects.create(
                    fiscal_year=next_year,
                    beginning_cash_on_hand=Decimal("1234.56"),
                    carried_forward_from=previous_year,
                    remarks="Temporary fiscal transition simulation.",
                )

                with patch(
                    "core.fiscal_year.timezone.localdate",
                    return_value=date(next_year, 1, 1),
                ):
                    activation_error = get_fiscal_year_activation_error(next_year)

                if activation_error:
                    raise CommandError(
                        f"Simulated transition did not pass: {activation_error}"
                    )

                raise _RollbackSimulation
        except _RollbackSimulation:
            self.stdout.write(self.style.SUCCESS(
                f"PASS: simulated FY {previous_year} to FY {next_year} transition. "
                "Temporary records were rolled back; active fiscal year and data were unchanged."
            ))
