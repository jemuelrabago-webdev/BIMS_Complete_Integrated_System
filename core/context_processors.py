
from .models import (
    ResidentAccountApplication,
    BarangaySettings,
    Notification,
)

# Existing BIMS role definitions
ADMIN = ("System Administrator",)
EXEC = ("System Administrator", "Punong Barangay")

SECRETARY = ("System Administrator", "Barangay Secretary")

RESIDENT_VIEW = (
    "System Administrator",
    "Barangay Secretary",
    "Punong Barangay",
)

CERT = ("System Administrator", "Barangay Secretary")
CERT_APPROVE = ("Barangay Treasurer",)
CERT_VIEW = (*CERT, *CERT_APPROVE, "Punong Barangay")

INCIDENT = (
    "System Administrator",
    "Barangay Secretary",
    "Punong Barangay",
    "Barangay Tanod",
)

FINANCE_VIEW = (
    "System Administrator",
    "Barangay Treasurer",
    "Punong Barangay",
)

CASES = (
    "System Administrator",
    "Barangay Secretary",
    "Punong Barangay",
    "Lupon Personnel",
)

ASSETS = ("System Administrator", "Barangay Treasurer")
ASSET_VIEW = (*ASSETS, "Punong Barangay")
HEALTH = ("System Administrator", "BHW")
ARCHIVE = ("System Administrator", "Barangay Secretary")
MONTHLY_MEETINGS = ("System Administrator", "Barangay Secretary", "Punong Barangay")
BARANGAY_ID_STAFF = ("System Administrator", "Barangay Secretary", "Punong Barangay")


def resident_portal_context(request):
    user = request.user

    context = {
        "is_resident_portal": False,
        "resident_portal_record": None,
        "profile_display_name": "",
        "profile_initials": "",
        "profile_role_label": "",

        "can_view_residents": False,
        "can_view_certificates": False,
        "can_view_incidents": False,
        "can_view_cases": False,
        "can_view_monthly_meetings": False,
        "can_view_finance": False,
        "can_view_households": False,
        "can_view_health": False,
        "can_view_assets": False,
        "can_view_announcements": False,
        "can_view_public_tickets": False,
        "can_view_archives": False,
        "can_view_sync": False,
        "can_view_audit": False,
        "can_view_public_portal": False,
        "can_manage_resident_applications": False,
        "can_manage_user_registry": False,
        "can_view_my_certificates": False,
        "can_view_my_staff_certificate_requests": False,
        "can_view_my_transactions": False,
        "can_manage_walkin_services": False,
        "can_view_barangay_ids": False,
        "can_view_my_barangay_ids": False,
        "resident_portal_status": "",
    }

    if not user.is_authenticated:
        return context

    display_name = " ".join(user.get_full_name().split()) or user.get_username()
    context["profile_display_name"] = display_name
    context["profile_initials"] = "".join(
        part[0] for part in display_name.split()[:2] if part
    ).upper()

    groups = set(
        user.groups.values_list("name", flat=True)
    )

    def has_any_role(*roles):
        return user.is_superuser or bool(groups.intersection(roles))

    # Staff navigation permissions
    context.update({
        "can_view_residents": has_any_role(*RESIDENT_VIEW),
        "can_view_certificates": has_any_role(*CERT_VIEW),
        "can_view_incidents": has_any_role(*INCIDENT),
        "can_view_cases": has_any_role(*CASES),
        "can_view_monthly_meetings": has_any_role(*MONTHLY_MEETINGS),
        "can_view_finance": has_any_role(*FINANCE_VIEW),
        "can_view_households": has_any_role(*RESIDENT_VIEW),
        "can_view_health": has_any_role(*HEALTH),
        "can_view_assets": has_any_role(*ASSET_VIEW),
        "can_view_announcements": has_any_role(
            *SECRETARY,
            "Punong Barangay",
        ),
        "can_view_public_tickets": has_any_role(*INCIDENT),
        "can_view_archives": has_any_role(*ARCHIVE),
        "can_view_sync": has_any_role(*ADMIN),
        "can_view_audit": has_any_role(*EXEC),
        "can_view_public_portal": True,
        "can_view_barangay_ids": has_any_role(*BARANGAY_ID_STAFF),
        "can_view_my_staff_certificate_requests": has_any_role(
            *CERT,
            *CERT_APPROVE,
        ),
        "can_view_my_transactions": has_any_role(*ADMIN, *CERT_APPROVE),
        "can_manage_walkin_services": has_any_role(*CERT),

        "can_manage_resident_applications": has_any_role(
            "System Administrator",
            "Barangay Secretary",
        ),

        "can_manage_user_registry": has_any_role(
            "System Administrator",
        ),
    })

    # Find any resident application so accounts awaiting linkage or review
    # still receive the restricted Resident Portal shell.
    application = (
        ResidentAccountApplication.objects
        .select_related("resident")
        .filter(user=user)
        .first()
    )

    # Staff access takes priority if an account has both
    # a resident application and an authorized staff role.
    staff_groups = (
        set(ADMIN)
        | set(EXEC)
        | set(SECRETARY)
        | set(RESIDENT_VIEW)
        | set(CERT_APPROVE)
        | set(INCIDENT)
        | set(FINANCE_VIEW)
        | set(CASES)
        | set(ASSETS)
        | {"Punong Barangay"}
        | set(HEALTH)
        | set(ARCHIVE)
    )

    is_staff = user.is_superuser or bool(
        groups.intersection(staff_groups)
    )

    if user.is_superuser or "System Administrator" in groups:
        context["profile_role_label"] = "System Administrator"
    elif is_staff:
        role_labels = {
            "Punong Barangay": "Punong Barangay",
            "Barangay Secretary": "Barangay Secretary",
            "Barangay Treasurer": "Barangay Treasurer",
            "Barangay Tanod": "Barangay Tanod",
            "Lupon Personnel": "Lupon Personnel",
            "BHW": "Barangay Health Worker",
        }
        context["profile_role_label"] = " · ".join(
            role_labels[group_name]
            for group_name in role_labels
            if group_name in groups
        ) or "Authorized User"
    else:
        context["profile_role_label"] = "Resident"

    if not is_staff:
        context["is_resident_portal"] = True
        context["resident_portal_record"] = (
            application.resident
            if application and application.resident_id
            else None
        )
        context["can_view_my_certificates"] = bool(
            application
            and application.status == ResidentAccountApplication.STATUS_APPROVED
            and application.resident_id
            and application.resident.status == "ACTIVE"
        )
        context["can_view_my_barangay_ids"] = context["can_view_my_certificates"]

        if not application:
            context["resident_portal_status"] = (
                "This account is not linked to a resident application yet. "
                "Contact barangay staff to complete resident account setup."
            )
        elif application.status == ResidentAccountApplication.STATUS_PENDING:
            context["resident_portal_status"] = (
                "Your resident account application is waiting for barangay review."
            )
        elif application.status == ResidentAccountApplication.STATUS_REJECTED:
            context["resident_portal_status"] = (
                "Your resident account application was not approved. "
                "Contact the Barangay Secretary for assistance."
            )
        elif not application.resident_id:
            context["resident_portal_status"] = (
                "Your account is approved. Barangay staff still need to link "
                "it to a resident record."
            )
        elif application.resident.status == "PENDING":
            context["resident_portal_status"] = (
                "Your resident record is linked and waiting for verification."
            )
        elif application.resident.status != "ACTIVE":
            context["resident_portal_status"] = (
                "Your resident record is not active. Contact barangay staff "
                "for assistance."
            )
        else:
            context["resident_portal_status"] = (
                "Your resident account is active and verified."
            )

    return context
def official_barangay_context(request):
    return {
        "barangay_settings": BarangaySettings.objects.filter(
            pk=1
        ).first()
    }


def notification_context(request):
    user = request.user
    unread_notification_count = 0
    login_popup_notifications = []
    show_login_notification_popup = False
    if user.is_authenticated:
        unread_notifications = Notification.objects.filter(
            recipient=user,
            read_at__isnull=True,
        )
        unread_notification_count = unread_notifications.count()
        show_login_notification_popup = request.session.pop(
            "show_notification_popup",
            False,
        )
        if show_login_notification_popup and unread_notification_count:
            login_popup_notifications = list(
                unread_notifications.select_related("actor")[:5]
            )
        else:
            show_login_notification_popup = False
    return {
        "unread_notification_count": unread_notification_count,
        "show_login_notification_popup": show_login_notification_popup,
        "login_popup_notifications": login_popup_notifications,
    }
