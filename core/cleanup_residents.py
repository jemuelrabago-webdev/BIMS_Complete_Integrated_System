
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "bims.settings")

import django
django.setup()

from django.db import transaction
from core.models import Resident, Household, CertificateRequest


def cleanup_residents():

    # Residents without certificate requests
    residents_to_delete = Resident.objects.filter(
        certificate_requests__isnull=True
    ).distinct()

    # Households not referenced by remaining Residents
    households_to_delete = Household.objects.all()

    print("\n========== CLEANUP PREVIEW ==========")

    print(
        "Residents to delete:",
        residents_to_delete.count()
    )

    for resident in residents_to_delete:
        print(
            f" - ID {resident.id}: "
            f"{resident.first_name} {resident.last_name}"
        )

    print(
        "\nResidents to preserve:",
        Resident.objects.filter(
            certificate_requests__isnull=False
        ).distinct().count()
    )

    print(
        "Certificate Requests to preserve:",
        CertificateRequest.objects.count()
    )

    print("Households to delete:", households_to_delete.count())

    print("\nBarangay Settings, Users, and Roles will remain untouched.")
    print("===================================")

    confirmation = input(
        "\nType CLEAN RESIDENT DATA to proceed: "
    )

    if confirmation != "CLEAN RESIDENT DATA":
        print("Cancelled. No data deleted.")
        return

    try:
        with transaction.atomic():

            residents_to_delete.delete()

            # Delete households only if no remaining residents reference them
            Household.objects.filter(
                resident__isnull=True
            ).delete()

        print("\nSUCCESS! Resident cleanup completed.")

    except Exception as error:
        print("\nFAILED! Database transaction rolled back.")
        print("Error:", error)


if __name__ == "__main__":
    cleanup_residents()
