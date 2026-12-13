
from decimal import Decimal

from django.db import transaction

from core.models import (
    BarangaySettings,
    TreasuryOpeningBalance,
    TreasuryYearEndClosing,
)


def reset_fiscal_year():
    settings = BarangaySettings.objects.first()

    if settings is None:
        raise RuntimeError("BarangaySettings record not found.")

    # Confirm the exact records before changing anything.
    if TreasuryOpeningBalance.objects.filter(
        fiscal_year__in=[2026, 2027, 2028]
    ).exists():
        raise RuntimeError(
            "Unexpected opening balance found. Reset cancelled."
        )

    expected_closings = [
        (2026, "APPROVED", Decimal("2090.00")),
        (2027, "APPROVED", Decimal("2090.00")),
    ]

    actual_closings = list(
        TreasuryYearEndClosing.objects.filter(
            fiscal_year__in=[2026, 2027]
        ).values_list(
            "fiscal_year", "status", "ending_cash_on_hand"
        ).order_by("fiscal_year")
    )

    if actual_closings != expected_closings:
        raise RuntimeError(
            f"Unexpected closing records: {actual_closings}"
        )

    # Perform the reset atomically.
    with transaction.atomic():
        TreasuryYearEndClosing.objects.filter(
            fiscal_year__in=[2026, 2027]
        ).delete()

        TreasuryOpeningBalance.objects.create(
            fiscal_year=2026,
            beginning_cash_on_hand=Decimal("0.00"),
            carried_forward_from=None,
            remarks=(
                "Initial FY2026 opening balance. "
                "Confirmed beginning cash: PHP 0.00."
            ),
            created_by=None,
        )

        settings.active_fiscal_year = 2026
        settings.save(update_fields=["active_fiscal_year"])

    print("FISCAL YEAR RESET SUCCESSFUL")
    print("Active fiscal year: 2026")
    print("FY2026 opening balance: PHP 0.00")
    print("FY2026 and FY2027 test closings removed.")
    print("Financial transactions and resident records preserved.")


reset_fiscal_year()
