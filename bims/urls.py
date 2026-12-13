from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from core import views

urlpatterns = [
    path("admin/", admin.site.urls),

    # Authentication
    path(
        "accounts/login/",
        views.BIMSLoginView.as_view(),
        name="login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),

    # Dashboard
    path("", views.dashboard, name="dashboard"),
    path("notifications/", views.notifications, name="notifications"),
    path(
        "notifications/read-all/",
        views.notifications_mark_all_read,
        name="notifications_mark_all_read",
    ),
    path(
        "notifications/<int:pk>/open/",
        views.notification_open,
        name="notification_open",
    ),

    # Public portal
    path("portal/", views.public_portal, name="public_portal"),
    path("portal/report/", views.public_ticket_create, name="public_ticket_create"),
    path(
        "barangay-id/verify/<str:token>/",
        views.barangay_id_verify,
        name="barangay_id_verify",
    ),

    # Residents
    path("residents/", views.residents, name="residents"),
    path("residents/new/", views.resident_create, name="resident_create"),
    path("residents/<int:pk>/edit/", views.resident_edit, name="resident_edit"),
    path("residents/<int:pk>/activate/", views.resident_activate, name="resident_activate"),
    path("residents/<int:pk>/deactivate/", views.resident_deactivate, name="resident_deactivate"),

    # Household Registry
    path("households/", views.households, name="households"),
    path("households/new/", views.household_create, name="household_create"),
    path("households/<int:pk>/edit/", views.household_edit, name="household_edit"),
    path(
        "households/<int:pk>/",
        views.household_detail,
        name="household_detail",
    ),
    path(
    "households/<int:pk>/delete/",
    views.household_delete,
    name="household_delete",
    ),
    # Health profiles
    path("health/", views.health_profiles, name="health_profiles"),
    path("health/new/", views.health_create, name="health_create"),
    path("health/children/", views.child_health_records, name="child_health_records"),
    path("health/children/new/", views.child_health_create, name="child_health_create"),
    path("health/children/<int:pk>/edit/", views.child_health_edit, name="child_health_edit"),
    path("health/children/<int:pk>/link/", views.child_health_link, name="child_health_link"),
    path(
        "health/children/<int:pk>/guardians/",
        views.child_guardian_links,
        name="child_guardian_links",
    ),
    path(
        "health/children/<int:pk>/guardians/<int:link_pk>/revoke/",
        views.child_guardian_revoke,
        name="child_guardian_revoke",
    ),
    path(
        "resident/my-children/immunizations/",
        views.my_children_immunizations,
        name="my_children_immunizations",
    ),
    path(
        "health/children/<int:pk>/create-resident/",
        views.child_health_create_resident,
        name="child_health_create_resident",
    ),
    path(
        "health/child-immunizations/",
        views.child_immunization_records,
        name="child_immunization_records",
    ),
    path(
        "health/child-immunizations/new/",
        views.child_immunization_create,
        name="child_immunization_create",
    ),
    path(
        "health/child-immunizations/print/",
        views.child_immunization_worklist_print,
        name="child_immunization_worklist_print",
    ),
    path(
        "health/child-immunizations/children/<int:child_pk>/print/",
        views.child_immunization_history_print,
        name="child_immunization_history_print",
    ),
    path(
        "health/child-immunizations/<int:pk>/edit/",
        views.child_immunization_edit,
        name="child_immunization_edit",
    ),

    # Certificates
    path(
        "walk-in/",
        views.walkin_service_request_new,
        name="walkin_service_request_new",
    ),
    path(
        "walk-in/residents/search/",
        views.walkin_resident_search,
        name="walkin_resident_search",
    ),
    path("certificates/", views.certificates, name="certificates"),
    path("certificates/new/", views.certificate_create, name="certificate_create"),
    path(
        "certificates/<int:pk>/print/",
        views.certificate_print,
        name="certificate_print",
    ),
    path(
        "certificates/<int:pk>/transition/<str:action>/",
        views.certificate_transition,
        name="certificate_transition",
    ),
    path(
        "certificates/<int:pk>/receipt/",
        views.certificate_receipt,
        name="certificate_receipt",
    ),

    # Resident Certificate Requests
    path(
        "resident/certificates/",
        views.resident_certificate_list,
        name="resident_certificate_list",
    ),
    path(
        "resident/certificates/new/",
        views.resident_certificate_create,
        name="resident_certificate_create",
    ),
    # Barangay ID issuance
    path("barangay-ids/", views.barangay_ids, name="barangay_ids"),
    path(
        "barangay-ids/<int:pk>/start-review/",
        views.barangay_id_start_review,
        name="barangay_id_start_review",
    ),
    path(
        "barangay-ids/<int:pk>/decision/",
        views.barangay_id_decide,
        name="barangay_id_decide",
    ),
    path(
        "barangay-ids/<int:pk>/issue/",
        views.barangay_id_issue,
        name="barangay_id_issue",
    ),
    path(
        "barangay-ids/<int:pk>/revoke/",
        views.barangay_id_revoke,
        name="barangay_id_revoke",
    ),
    path(
        "barangay-ids/<int:pk>/print/",
        views.barangay_id_print,
        name="barangay_id_print",
    ),
    path(
        "resident/barangay-ids/",
        views.resident_barangay_ids,
        name="resident_barangay_ids",
    ),
    path(
        "resident/barangay-ids/new/",
        views.resident_barangay_id_request,
        name="resident_barangay_id_request",
    ),
    # Incidents and public tickets
    path("incidents/", views.incidents, name="incidents"),
    path("incidents/new/", views.incident_create, name="incident_create"),
    path(
        "incidents/<int:pk>/transition/<str:action>/",
        views.incident_transition,
        name="incident_transition",
    ),
    path(
    "incidents/<int:pk>/progress/",
    views.incident_update_progress,
    name="incident_update_progress",
    ),
    path(
    "incidents/<int:pk>/assign/",
    views.incident_assign,
    name="incident_assign",
    ),
    path("public-tickets/", views.public_tickets, name="public_tickets"),
    path(
        "public-tickets/<int:pk>/status/",
        views.public_ticket_transition,
        name="public_ticket_transition",
    ),
    # Finance
    path("finance/", views.finance, name="finance"),
    path(
        "finance/record/",
        views.treasury_transaction_create,
        name="treasury_transaction_create",
    ),
    path(
    "finance/year-end-closing/new/",
    views.treasury_year_end_closing_create,
    name="treasury_year_end_closing_create",
    ),
    path(
    "finance/year-end-closing/<int:pk>/approve/",
    views.treasury_year_end_closing_approve,
    name="treasury_year_end_closing_approve",
    ),
    path(
        "finance/year-end-closing/<int:pk>/reopen/",
        views.treasury_year_end_closing_reopen_request,
        name="treasury_year_end_closing_reopen_request",
    ),
    path(
        "finance/year-end-reopen/<int:pk>/<str:action>/",
        views.treasury_year_end_reopen_decision,
        name="treasury_year_end_reopen_decision",
    ),
    path(
        "finance/year-end-closing/<int:pk>/refresh/",
        views.treasury_year_end_closing_refresh,
        name="treasury_year_end_closing_refresh",
    ),
    path(
    "finance/year-end-closing/<int:pk>/print/",
    views.treasury_year_end_closing_print,
    name="treasury_year_end_closing_print",
    ),
    path("my-transactions/", views.my_transactions, name="my_transactions"),
    path("finance/new/", views.transaction_create, name="transaction_create"),
    path(
        "finance/reference-preview/",
        views.transaction_reference_preview,
        name="transaction_reference_preview"
    ),
    path(
        "finance/<int:pk>/transition/<str:action>/",
        views.finance_transition,
        name="transaction_transition",
    ),
    path(
        "barangay-settings/",
        views.barangay_settings,
        name="barangay_settings",
    ),
    path(
        "change-active-fiscal-year/",
        views.change_active_fiscal_year,
        name="change_active_fiscal_year",
    ),
    # Cash Management
    path("cash-management/", views.cash_management, name="cash_management"),
    path("cash-management/new/", views.cash_management_create, name="cash_management_create"),

    path(
        "cash-management/reference-preview/",
        views.cash_management_reference_preview,
        name="cash_management_reference_preview",
    ),

    path(
        "cash-management/<int:pk>/transition/<str:action>/",
        views.cash_management_transition,
        name="cash_management_transition",
    ),

    path(
        "cash-management/history/",
        views.cash_management_history,
        name="cash_management_history",
    ),
    # Cases and audit log
    path("cases/", views.cases, name="cases"),
    path("cases/new/", views.case_create, name="case_create"),
    path(
        "cases/<int:pk>/",
        views.case_detail,
        name="case_detail",
    ),
    path(
    "cases/<int:pk>/assign/",
    views.case_assign,
    name="case_assign",
    ),
    path(
        "case-assignments/<int:pk>/deactivate/",
        views.case_assignment_deactivate,
        name="case_assignment_deactivate",
    ),
    path(
    "cases/<int:pk>/hearings/new/",
    views.case_hearing_create,
    name="case_hearing_create",
    ),
    path(
        "case-hearings/<int:pk>/update/",
        views.case_hearing_update,
        name="case_hearing_update",
    ),
    path(
        "cases/<int:pk>/proceedings/new/",
        views.case_proceeding_create,
        name="case_proceeding_create",
    ),
    path(
        "cases/<int:pk>/settlement/new/",
        views.case_settlement_create,
        name="case_settlement_create",
    ),
    path(
        "case-settlements/<int:pk>/compliance/",
        views.case_settlement_compliance,
        name="case_settlement_compliance",
    ),
    path(
        "cases/<int:pk>/documents/upload/",
        views.case_document_upload,
        name="case_document_upload",
    ),
    path(
        "cases/documents/<int:pk>/view/",
        views.case_document_view,
        name="case_document_view",
    ),

    path(
        "cases/<int:pk>/confidential-notes/edit/",
        views.case_confidential_notes_edit,
        name="case_confidential_notes_edit",
    ),

    path(
        "cases/<int:pk>/print/",
        views.case_print,
        name="case_print",
    ),
    path(
        "cases/<int:pk>/summons/",
        views.case_summons,
        name="case_summons",
    ),
    path(
        "case-summons/<int:pk>/service-update/",
        views.case_summons_service_update,
        name="case_summons_service_update",
    ),
    # Monthly meeting minutes
    path("meetings/", views.monthly_meetings, name="monthly_meetings"),
    path("meetings/new/", views.monthly_meeting_create, name="monthly_meeting_create"),
    path("meetings/ai-revise/", views.monthly_meeting_ai_revise, name="monthly_meeting_ai_revise"),
    path("meetings/<int:pk>/", views.monthly_meeting_detail, name="monthly_meeting_detail"),
    path("meetings/<int:pk>/edit/", views.monthly_meeting_edit, name="monthly_meeting_edit"),
    path("meetings/<int:pk>/review/", views.monthly_meeting_review, name="monthly_meeting_review"),
    path("meetings/<int:pk>/print/", views.monthly_meeting_print, name="monthly_meeting_print"),
    path("audit/", views.audit_log, name="audit_log"),
    # Assets
    path("assets/", views.assets, name="assets"),
    path("assets/new/", views.asset_create, name="asset_create"),
    path("assets/export/", views.asset_inventory_export, name="asset_inventory_export"),
    path("assets/print/", views.asset_inventory_print, name="asset_inventory_print"),
    path("assets/counts/", views.asset_count_list, name="asset_count_list"),
    path("assets/counts/new/", views.asset_count_create, name="asset_count_create"),
    path("assets/counts/<int:pk>/", views.asset_count_detail, name="asset_count_detail"),
    path("assets/counts/<int:pk>/complete/", views.asset_count_complete, name="asset_count_complete"),
    path("assets/counts/<int:pk>/print/", views.asset_count_print, name="asset_count_print"),
    path("assets/<int:pk>/", views.asset_detail, name="asset_detail"),
    path("assets/<int:pk>/edit/", views.asset_edit, name="asset_edit"),
    path("assets/<int:pk>/activity/", views.asset_activity_create, name="asset_activity_create"),
    path("assets/<int:pk>/label/", views.asset_label, name="asset_label"),

    # Announcements
    path("announcements/", views.announcements, name="announcements"),
    path("announcements/new/", views.announcement_create, name="announcement_create"),
    path("announcements/<int:pk>/edit/", views.announcement_edit, name="announcement_edit"),
    path("announcements/<int:pk>/preview/", views.announcement_preview, name="announcement_preview"),
    path("announcements/<int:pk>/review/", views.announcement_review, name="announcement_review"),
    path("announcements/<int:pk>/archive/", views.announcement_archive, name="announcement_archive"),
    path("announcements/<int:pk>/attachment/", views.announcement_attachment, name="announcement_attachment"),

    # Archives and synchronization
    path("archives/", views.archives, name="archives"),
    path(
        "archives/verify/",
        views.verify_archives,
        name="verify_archives",
    ),
    path(
        "archives/residents/run/",
        views.archive_inactive_residents,
        name="archive_inactive_residents",
    ),
    path(
        "archives/<int:archive_id>/restore/",
        views.restore_archived_resident,
        name="restore_archived_resident",
    ),
    path("sync-status/", views.sync_status, name="sync_status"),

    # User Registry
    path("user-registry/", views.user_registry, name="user_registry"),
    path(
        "user-registry/new/",
        views.user_registry_create,
        name="user_registry_create",
    ),
    path(
        "user-registry/<int:pk>/edit/",
        views.user_registry_edit,
        name="user_registry_edit",
    ),
    path(
        "resident-register/",
        views.resident_register,
        name="resident_register",
    ),
    path(
    "resident-applications/",
    views.resident_application_list,
    name="resident_application_list",
    ),
    path(
    "resident-applications/<int:application_id>/review/",
    views.review_resident_application,
    name="review_resident_application",
    ),

    path(
        "resident-applications/<int:application_id>/verify/",
        views.resident_application_verify,
        name="resident_application_verify",
    ),

    path(
        "resident-applications/<int:application_id>/link/<int:resident_id>/",
        views.resident_application_link,
        name="resident_application_link",
    ),
    path(
        "resident-applications/<int:application_id>/create-resident/",
        views.resident_application_create_resident,
        name="resident_application_create_resident",
    ),


]
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
