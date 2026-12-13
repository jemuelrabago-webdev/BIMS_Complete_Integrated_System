
from django.utils import timezone


INITIAL_BASELINE_YEAR = 2026


def get_active_fiscal_year():
    """
    Return the active fiscal year configured in BarangaySettings.

    If the settings record does not exist, use the current
    calendar year as a safe fallback.
    """
    from .models import BarangaySettings

    settings_obj = (
        BarangaySettings.objects
        .filter(pk=1)
        .only("active_fiscal_year")
        .first()
    )

    if settings_obj:
        return settings_obj.active_fiscal_year

    return timezone.localdate().year


def get_fiscal_year_activation_error(fiscal_year):
    """Return why a fiscal year is not ready to become active, if any."""
    from decimal import Decimal

    from .models import TreasuryOpeningBalance, TreasuryYearEndClosing

    current_year = timezone.localdate().year
    if fiscal_year > current_year:
        previous_year = fiscal_year - 1
        return (
            f"FY {previous_year} has not ended. Complete its year-end "
            "closing before activating the next fiscal year."
        )

    opening = TreasuryOpeningBalance.objects.filter(
        fiscal_year=fiscal_year
    ).first()
    if opening is None:
        return (
            f"FY {fiscal_year} has no official opening balance. "
            "Initialize the fiscal year before activating it."
        )

    if fiscal_year < INITIAL_BASELINE_YEAR:
        # Preserve access to previously configured historical years.
        return None

    if fiscal_year == INITIAL_BASELINE_YEAR:
        if (
            opening.carried_forward_from is not None
            or opening.beginning_cash_on_hand != Decimal("0.00")
        ):
            return (
                f"FY {INITIAL_BASELINE_YEAR} must use the initial "
                "₱0.00 baseline opening balance."
            )
        return None

    previous_year = fiscal_year - 1
    previous_closing = TreasuryYearEndClosing.objects.filter(
        fiscal_year=previous_year
    ).first()
    if previous_closing is None or previous_closing.status != "APPROVED":
        return (
            f"FY {previous_year} must have an approved year-end closing "
            "before this fiscal year can be activated."
        )

    if (
        opening.carried_forward_from != previous_year
        or opening.beginning_cash_on_hand
        != previous_closing.ending_cash_on_hand
    ):
        return (
            f"FY {fiscal_year} opening balance does not match the approved "
            f"FY {previous_year} closing. Manual reconciliation is required."
        )

    return None


def fiscal_year_is_closed(fiscal_year):
    """Whether an approved treasury closing exists for the year."""
    from .models import TreasuryYearEndClosing

    return TreasuryYearEndClosing.objects.filter(
        fiscal_year=fiscal_year,
        status="APPROVED",
    ).exists()


def filter_by_fiscal_year(queryset, date_field, year=None):
    """
    Filter a queryset using the selected fiscal year.

    Parameters:
        queryset: Django QuerySet
        date_field: Date field name, including relationship
                    paths when necessary.
        year: Optional fiscal year. Uses the active year
              when omitted.

    Example:
        filter_by_fiscal_year(
            FinancialTransaction.objects.all(),
            "transaction_date"
        )

        filter_by_fiscal_year(
            CaseHearing.objects.all(),
            "case__incident_date"
        )
    """
    selected_year = (
        year if year is not None
        else get_active_fiscal_year()
    )

    lookup = f"{date_field}__year"

    return queryset.filter(**{lookup: selected_year})
