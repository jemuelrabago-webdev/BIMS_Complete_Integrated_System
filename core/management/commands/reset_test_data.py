from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from core.models import (
    Announcement,
    ArchiveRecord,
    AssetInventory,
    AuditLog,
    BarangayCase,
    BarangaySettings,
    CashManagement,
    CaseAssignment,
    CaseDocument,
    CaseHearing,
    CaseParty,
    CaseProceeding,
    CaseSettlement,
    CertificateRequest,
    FinancialTransaction,
    HealthProfile,
    Household,
    Incident,
    PublicIncidentTicket,
    Resident,
    ResidentAccountApplication,
    SyncOutbox,
    TreasuryOpeningBalance,
    TreasuryYearEndClosing,
    TreasuryYearEndReopenRequest,
)


class Command(BaseCommand):
    help = (
        "Clear operational test records while preserving accounts, roles, "
        "and barangay settings. Reinitialize FY2026 at a zero opening balance."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Confirm deletion of operational records.",
        )

    def handle(self, *args, **options):
        if not options["confirm"]:
            raise CommandError(
                "Reset not run. Use --confirm after creating a database backup."
            )
        if connection.vendor != "sqlite":
            raise CommandError(
                "This test reset is restricted to the local SQLite database."
            )

        settings_obj = BarangaySettings.objects.filter(pk=1).first()
        if settings_obj is None:
            raise CommandError("BarangaySettings record not found; reset cancelled.")

        clear_order = [
            TreasuryYearEndReopenRequest,
            CertificateRequest,
            HealthProfile,
            ResidentAccountApplication,
            TreasuryYearEndClosing,
            TreasuryOpeningBalance,
            CaseProceeding,
            CaseParty,
            CaseAssignment,
            CaseHearing,
            CaseSettlement,
            CaseDocument,
            FinancialTransaction,
            CashManagement,
            Incident,
            PublicIncidentTicket,
            AssetInventory,
            Announcement,
            SyncOutbox,
            ArchiveRecord,
            BarangayCase,
            Household,
            Resident,
            AuditLog,
        ]

        with transaction.atomic():
            for model in clear_order:
                model.objects.all().delete()

            TreasuryOpeningBalance.objects.create(
                fiscal_year=2026,
                beginning_cash_on_hand=Decimal("0.00"),
                carried_forward_from=None,
                remarks="Initial FY2026 test baseline opening balance.",
                created_by=None,
            )
            settings_obj.active_fiscal_year = 2026
            settings_obj.save(update_fields=["active_fiscal_year"])

        self.stdout.write(self.style.SUCCESS(
            "Operational test data cleared. Accounts, roles, and barangay "
            "settings were preserved; FY2026 was reset to a PHP 0.00 baseline."
        ))
