
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from django.utils import timezone

from core.models import (
    AuditLog,
    CashManagement,
    FinancialTransaction,
    TreasuryOpeningBalance,
    TreasuryYearEndClosing,
)

from core.treasury import calculate_year_end_closing
from core.fiscal_year import INITIAL_BASELINE_YEAR


class Command(BaseCommand):
    help = (
        "Automatically prepare a draft Treasury Year-End Closing "
        "using the approved opening balance and fiscal-year transactions."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--year",
            type=int,
            help="Fiscal year to close. Defaults to the previous calendar year.",
        )

        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview the closing without creating a database record.",
        )

    def handle(self, *args, **options):
        current_year = timezone.localdate().year

        fiscal_year = (
            options["year"]
            if options["year"] is not None
            else current_year - 1
        )

        dry_run = options["dry_run"]

        if not 2000 <= fiscal_year <= 2100:
            raise CommandError("Please specify a valid fiscal year.")

        if fiscal_year >= current_year:
            raise CommandError(
                "Year-End Closing can only be prepared for a completed "
                "fiscal year."
            )

        with transaction.atomic():

            existing_closing = (
                TreasuryYearEndClosing.objects.filter(
                    fiscal_year=fiscal_year
                ).first()
            )

            if existing_closing:
                raise CommandError(
                    f"A Year-End Closing already exists for FY {fiscal_year}. "
                    f"Current status: {existing_closing.status}. "
                    "No changes were made."
                )

            opening_record = (
                TreasuryOpeningBalance.objects.filter(
                    fiscal_year=fiscal_year
                ).first()
            )

            if not opening_record:
                raise CommandError(
                    f"No opening balance exists for FY {fiscal_year}. "
                    "Closing preparation has been stopped."
                )

            draft_financial_count = FinancialTransaction.objects.filter(
                transaction_date__year=fiscal_year,
                status="DRAFT",
            ).count()
            pending_cash_count = CashManagement.objects.filter(
                transaction_date__year=fiscal_year,
                status="PENDING",
            ).count()
            if draft_financial_count or pending_cash_count:
                raise CommandError(
                    f"FY {fiscal_year} still has "
                    f"{draft_financial_count} draft financial transaction(s) "
                    f"and {pending_cash_count} cash entry/entries awaiting "
                    "verification. Resolve them before preparing the closing."
                )

            # Initial baseline year: no previous-year closing is required.
            if fiscal_year == INITIAL_BASELINE_YEAR:
                if (
                    opening_record.carried_forward_from is not None
                    or opening_record.beginning_cash_on_hand
                    != Decimal("0.00")
                ):
                    raise CommandError(
                        "FY2026 must use the confirmed initial baseline "
                        "of ₱0.00 with no previous-year carry-forward."
                    )

            # All subsequent years require an approved previous closing.
            elif fiscal_year != INITIAL_BASELINE_YEAR:
                previous_closing = (
                    TreasuryYearEndClosing.objects.filter(
                        fiscal_year=fiscal_year - 1
                    ).first()
                )

                if (
                    opening_record.carried_forward_from
                    != fiscal_year - 1
                    or not previous_closing
                    or previous_closing.status != "APPROVED"
                    or opening_record.beginning_cash_on_hand
                    != previous_closing.ending_cash_on_hand
                ):
                    raise CommandError(
                        f"FY {fiscal_year} opening balance does not match "
                        "the previous approved closing. Manual review "
                        "is required."
                    )

            calculation = calculate_year_end_closing(
                fiscal_year,
                opening_record.beginning_cash_on_hand,
            )

            ending_balance = calculation["ending_cash_on_hand"]

            if dry_run:
                self.stdout.write(
                    self.style.WARNING(
                        f"DRY RUN: FY {fiscal_year} closing preview\n"
                        f"Beginning Cash on Hand: "
                        f"₱{calculation['beginning_cash_on_hand']:,.2f}\n"
                        f"Total Collections: "
                        f"₱{calculation['total_collections']:,.2f}\n"
                        f"Cash Disbursements: "
                        f"₱{calculation['cash_disbursements']:,.2f}\n"
                        f"Verified Bank Deposits: "
                        f"₱{calculation['verified_deposits']:,.2f}\n"
                        f"Verified Cash Deductions: "
                        f"₱{calculation['verified_deductions']:,.2f}\n"
                        f"Adjustment Increases: "
                        f"₱{calculation['adjustment_increases']:,.2f}\n"
                        f"Adjustment Decreases: "
                        f"₱{calculation['adjustment_decreases']:,.2f}\n"
                        f"Ending Cash on Hand: ₱{ending_balance:,.2f}\n"
                        "No database changes were saved."
                    )
                )
                return

            try:
                closing = TreasuryYearEndClosing.objects.create(
                    fiscal_year=fiscal_year,
                    beginning_cash_on_hand=(
                        calculation["beginning_cash_on_hand"]
                    ),
                    ending_cash_on_hand=ending_balance,
                    status="DRAFT",
                    prepared_by=None,
                    approved_by=None,
                    approved_at=None,
                    remarks=(
                        "Automatically prepared by BIMS Year-End Closing "
                        "Automation. Awaiting independent review and approval."
                    ),
                )
            except IntegrityError:
                raise CommandError(
                    f"A Year-End Closing for FY {fiscal_year} "
                    "was created by another process. "
                    "No duplicate closing was created."
                )

            AuditLog.objects.create(
                actor=None,
                action="AUTO_PREPARED",
                model_name="TreasuryYearEndClosing",
                object_id=str(closing.pk),
                detail=(
                    f"Automatically prepared year-end closing for FY {fiscal_year}. "
                    f"Ending Cash on Hand: ₱{closing.ending_cash_on_hand:,.2f}. "
                    "Status: DRAFT. Awaiting independent review and approval."
                ),
            )

            self.stdout.write(
                self.style.SUCCESS(
                    f"FY {fiscal_year} Year-End Closing prepared successfully."
                )
            )

            self.stdout.write(
                f"Closing record ID: {closing.pk}"
            )

            self.stdout.write(
                f"Ending Cash on Hand: ₱{ending_balance:,.2f}"
            )

            self.stdout.write(
                self.style.WARNING(
                    "Status: DRAFT. Independent approval is still required."
                )
            )
