
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import (
    BarangaySettings,
    CashManagement,
    FinancialTransaction,
    TreasuryOpeningBalance,
    TreasuryYearEndClosing,
)


class Command(BaseCommand):
    help = (
        "Initialize a fiscal year and carry forward "
        "the previous approved year's ending cash balance."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--year",
            type=int,
            help="Fiscal year to initialize. Defaults to the current year.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview without saving database changes.",
        )
        parser.add_argument(
            "--no-activate",
            action="store_true",
            help="Create or verify the opening balance without changing "
                 "the active fiscal year.",
        )

    def handle(self, *args, **options):
        fiscal_year = (
            options["year"]
            if options["year"] is not None
            else timezone.localdate().year
        )

        dry_run = options["dry_run"]
        no_activate = options["no_activate"]
        previous_year = fiscal_year - 1
        current_year = timezone.localdate().year

        if not 2000 <= fiscal_year <= 2100:
            raise CommandError("Please specify a valid fiscal year.")

        if previous_year >= current_year:
            raise CommandError(
                f"FY {previous_year} has not ended. Complete its year-end "
                "closing before initializing the next fiscal year."
            )

        with transaction.atomic():
            settings_obj = (
                BarangaySettings.objects
                .select_for_update()
                .order_by("pk")
                .first()
            )

            if not settings_obj:
                raise CommandError(
                    "BarangaySettings record does not exist."
                )

            previous_closing = (
                TreasuryYearEndClosing.objects.filter(
                    fiscal_year=previous_year
                ).first()
            )

            if not previous_closing:
                raise CommandError(
                    f"No Year-End Closing exists for FY {previous_year}."
                )

            if previous_closing.status != "APPROVED":
                raise CommandError(
                    f"FY {previous_year} is not approved. "
                    "Carry-forward cannot proceed."
                )

            draft_financial_count = FinancialTransaction.objects.filter(
                transaction_date__year=previous_year,
                status="DRAFT",
            ).count()
            pending_cash_count = CashManagement.objects.filter(
                transaction_date__year=previous_year,
                status="PENDING",
            ).count()
            if draft_financial_count or pending_cash_count:
                raise CommandError(
                    f"FY {previous_year} still has "
                    f"{draft_financial_count} draft financial transaction(s) "
                    f"and {pending_cash_count} cash entry/entries awaiting "
                    "verification. Resolve them before carrying the balance forward."
                )

            opening_amount = (
                previous_closing.ending_cash_on_hand
                if previous_closing.ending_cash_on_hand is not None
                else Decimal("0.00")
            )

            existing_opening = (
                TreasuryOpeningBalance.objects.filter(
                    fiscal_year=fiscal_year
                ).first()
            )

            if existing_opening:
                if (
                    existing_opening.carried_forward_from != previous_year
                    or existing_opening.beginning_cash_on_hand
                    != opening_amount
                ):
                    raise CommandError(
                        f"FY {fiscal_year} already has an opening balance "
                        "that differs from the previous approved closing. "
                        "Manual reconciliation is required."
                    )

                self.stdout.write(
                    self.style.SUCCESS(
                        f"FY {fiscal_year} opening balance verified: "
                        f"₱{existing_opening.beginning_cash_on_hand:,.2f}"
                    )
                )

            else:
                if dry_run:
                    self.stdout.write(
                        self.style.WARNING(
                            f"DRY RUN: FY {fiscal_year} opening balance "
                            f"would be created with ₱{opening_amount:,.2f}."
                        )
                    )
                else:
                    TreasuryOpeningBalance.objects.create(
                        fiscal_year=fiscal_year,
                        beginning_cash_on_hand=opening_amount,
                        carried_forward_from=previous_year,
                        remarks=(
                            f"Automatically carried forward from "
                            f"approved FY {previous_year} closing."
                        ),
                    )

                    self.stdout.write(
                        self.style.SUCCESS(
                            f"FY {fiscal_year} opening balance created: "
                            f"₱{opening_amount:,.2f}"
                        )
                    )

            if dry_run:
                if no_activate:
                    self.stdout.write(
                        "DRY RUN: Active fiscal year would remain unchanged."
                    )
                else:
                    self.stdout.write(
                        f"DRY RUN: Active fiscal year would become "
                        f"{fiscal_year}."
                    )
                return

            if not no_activate:
                settings_obj.active_fiscal_year = fiscal_year
                settings_obj.save(
                    update_fields=["active_fiscal_year", "updated_at"]
                )

                settings_obj.refresh_from_db(
                    fields=["active_fiscal_year"]
                )

                if settings_obj.active_fiscal_year != fiscal_year:
                    raise CommandError(
                        "Opening balance was processed, but active fiscal "
                        "year verification failed."
                    )

                self.stdout.write(
                    self.style.SUCCESS(
                        f"Active fiscal year verified: "
                        f"{settings_obj.active_fiscal_year}"
                    )
                )
            else:
                self.stdout.write(
                    self.style.WARNING(
                        "Active fiscal year was not changed."
                    )
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"FY {fiscal_year} initialization completed. "
                f"Beginning Cash on Hand: ₱{opening_amount:,.2f}"
            )
        )
