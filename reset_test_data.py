
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "bims.settings")

import django
django.setup()

from django.apps import apps
from django.conf import settings
from django.db import transaction


# MODELS THAT MUST BE PRESERVED
PRESERVE_MODELS = {
    "auth.User",
    "auth.Group",
    "auth.Permission",
    "contenttypes.ContentType",
    "sessions.Session",

    "core.BarangaySettings",
    "core.Resident",
    "core.CertificateRequest",
    "core.FinancialTransaction",
    "core.CashManagement",

    settings.AUTH_USER_MODEL,
}


def reset_operational_data():

    # Explicitly selected models for clearing
    CLEAR_MODELS = {
        "core.HealthProfile",
        "core.Incident",
        "core.PublicIncidentTicket",
        "core.BarangayCase",
        "core.CaseParty",
        "core.CaseAssignment",
        "core.CaseHearing",
        "core.CaseProceeding",
        "core.CaseSettlement",
        "core.CaseDocument",
        "core.AuditLog",
        "core.AssetInventory",
        "core.Announcement",
        "core.ArchiveRecord",
        "core.SyncOutbox",
        "core.ResidentAccountApplication",
    }

    models_to_clear = []

    for model in apps.get_models():

        label = model._meta.label

        if label not in CLEAR_MODELS:
            continue

        if label in PRESERVE_MODELS:
            continue

        if model._meta.auto_created:
            continue

        if not model._meta.managed:
            continue

        models_to_clear.append(model)

    print("\n========== BIMS RESET PREVIEW ==========")

    print("\nDATA TO CLEAR:")
    for model in models_to_clear:
        print(f" - {model._meta.label}")

    print("\nDATA TO PRESERVE:")
    for label in sorted(PRESERVE_MODELS):
        print(f" - {label}")

    print("\nResidents and Certificate Requests will remain intact.")
    print("Barangay Settings and system functionality are untouched.")
    print("=====================================")

    confirmation = input(
        "\nType DELETE BIMS DATA to proceed: "
    )

    if confirmation != "DELETE BIMS DATA":
        print("\nCancelled. No data deleted.")
        return

    try:
        with transaction.atomic():
            for model in reversed(models_to_clear):
                model.objects.all().delete()

        print("\nSUCCESS! Selected test data has been cleared.")

    except Exception as error:
        print("\nFAILED! Database transaction rolled back.")
        print(f"Error: {error}")


if __name__ == "__main__":
    reset_operational_data()
