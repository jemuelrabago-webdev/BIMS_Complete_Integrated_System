from django.contrib import admin
from .models import (
    Resident,
    CertificateRequest,
    Incident,
    FinancialTransaction,
    CashManagement,
    TreasuryYearEndClosing,
    TreasuryYearEndReopenRequest,
    TreasuryOpeningBalance,
    BarangayCase,
    AuditLog,
    Household,
    HealthProfile,
    ChildHealthRecord,
    ChildImmunizationRecord,
    AssetInventory,
    AssetActivity,
    AssetInventoryCount,
    AssetInventoryCountItem,
    Announcement,
    PublicIncidentTicket,
    ArchiveRecord,
    SyncOutbox,
    BarangaySettings,
    MonthlyMeeting,
    MonthlyMeetingAttendee,
    MonthlyMeetingAgendaItem,
    MonthlyMeetingMinutesRevision,
)
@admin.register(Resident)
class ResidentAdmin(admin.ModelAdmin):
    list_display = ("last_name", "first_name", "household_no", "sitio_purok", "status")
    list_filter = ("status", "sex", "sitio_purok")
    search_fields = ("first_name", "last_name", "household_no", "contact_number")

@admin.register(CertificateRequest)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ("resident", "certificate_type", "status", "fee_amount", "serial_number", "created_at")
    list_filter = ("status", "certificate_type")
    search_fields = ("resident__first_name", "resident__last_name", "serial_number")
    readonly_fields = (
        "status",
        "serial_number",
        "approved_by",
        "issued_at",
        "fee_amount",
        "payment_received_by",
        "payment_received_at",
        "receipt_number",
    )

@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ("category", "incident_date", "status", "confidential", "reported_by")
    list_filter = ("status", "confidential", "category")

@admin.register(FinancialTransaction)
class FinanceAdmin(admin.ModelAdmin):
    list_display = ("transaction_date", "kind", "description", "amount", "status", "receipt_reference")
    list_filter = ("kind", "status", "transaction_date")
    readonly_fields = [f.name for f in FinancialTransaction._meta.fields]
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(BarangayCase)
class CaseAdmin(admin.ModelAdmin):
    list_display = ("case_number", "case_type", "hearing_date", "status")
    list_filter = ("status", "case_type")

@admin.register(AuditLog)
class AuditAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "actor", "action", "model_name", "object_id")
    readonly_fields = [f.name for f in AuditLog._meta.fields]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(HealthProfile)
class HealthAdmin(admin.ModelAdmin):
    list_display = ("resident", "nutrition_status", "updated_at")
    search_fields = ("resident__first_name", "resident__last_name")
    def has_module_permission(self, request):
        return request.user.is_superuser or request.user.groups.filter(name__in=["System Administrator", "BHW"]).exists()


@admin.register(ChildImmunizationRecord)
class ChildImmunizationAdmin(admin.ModelAdmin):
    list_display = ("child_profile", "vaccine_name", "dose", "administered_date", "next_due_date")
    list_filter = ("administered_date", "vaccine_name")
    search_fields = ("resident__first_name", "resident__last_name", "vaccine_name")

    def _can_access_health_data(self, request):
        return request.user.is_superuser or request.user.groups.filter(
            name__in=["System Administrator", "BHW"]
        ).exists()

    def has_module_permission(self, request):
        return self._can_access_health_data(request)

    def has_view_permission(self, request, obj=None):
        return self._can_access_health_data(request)

    def has_add_permission(self, request):
        return self._can_access_health_data(request)

    def has_change_permission(self, request, obj=None):
        return self._can_access_health_data(request)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ChildHealthRecord)
class ChildHealthRecordAdmin(admin.ModelAdmin):
    list_display = ("child_code", "child_name", "birth_date", "sitio_purok", "registry_status")
    search_fields = ("first_name", "last_name", "parent_guardian_name", "household_no")

    def _can_access_health_data(self, request):
        return request.user.is_superuser or request.user.groups.filter(
            name__in=["System Administrator", "BHW"]
        ).exists()

    def has_module_permission(self, request):
        return self._can_access_health_data(request)

    def has_view_permission(self, request, obj=None):
        return self._can_access_health_data(request)

    def has_add_permission(self, request):
        return self._can_access_health_data(request)

    def has_change_permission(self, request, obj=None):
        return self._can_access_health_data(request)

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(Household)
class HouseholdAdmin(admin.ModelAdmin):
    list_display = ("household_no", "head_name", "sitio_purok")
    search_fields = ("household_no", "head_name")

@admin.register(AssetInventory)
class AssetAdmin(admin.ModelAdmin):
    list_display = ("asset_code", "name", "category", "quantity", "location", "custodian", "status", "condition")
    list_filter = ("status", "condition", "category", "location")
    search_fields = ("asset_code", "name", "serial_number", "custodian", "location")

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return ("status", "condition", "quantity", "location", "custodian", "created_by", "created_at", "updated_at")
        return ()


@admin.register(AssetActivity)
class AssetActivityAdmin(admin.ModelAdmin):
    list_display = ("asset", "event_type", "created_at", "recorded_by")
    list_filter = ("event_type", "created_at")
    search_fields = ("asset__asset_code", "asset__name", "details")
    readonly_fields = [field.name for field in AssetActivity._meta.fields]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


class AssetInventoryCountItemInline(admin.TabularInline):
    model = AssetInventoryCountItem
    extra = 0
    readonly_fields = [field.name for field in AssetInventoryCountItem._meta.fields]
    can_delete = False


@admin.register(AssetInventoryCount)
class AssetInventoryCountAdmin(admin.ModelAdmin):
    list_display = ("title", "count_date", "status", "prepared_by")
    list_filter = ("status", "count_date")
    inlines = [AssetInventoryCountItemInline]
    readonly_fields = [field.name for field in AssetInventoryCount._meta.fields]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "published", "publish_from", "publish_until")

@admin.register(PublicIncidentTicket)
class PublicTicketAdmin(admin.ModelAdmin):
    list_display = ("ticket_number", "category", "status", "created_at")
    readonly_fields = ("ticket_number", "created_at", "updated_at")

@admin.register(ArchiveRecord)
class ArchiveAdmin(admin.ModelAdmin):
    list_display = ("source_model", "source_pk", "archived_at", "reason")
    readonly_fields = [f.name for f in ArchiveRecord._meta.fields]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(SyncOutbox)
class SyncAdmin(admin.ModelAdmin):
    list_display = ("entity_type", "entity_id", "status", "attempt_count", "created_at")
    readonly_fields = [f.name for f in SyncOutbox._meta.fields]
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(BarangaySettings)
class BarangaySettingsAdmin(admin.ModelAdmin):
    list_display = (
        "barangay_name",
        "active_fiscal_year",
        "municipality",
        "province",
    )

    fields = (
        "active_fiscal_year",
        "barangay_name",
        "municipality",
        "province",
        "region",
        "office_address",
        "contact_number",
        "official_email",
        "punong_barangay_name",
        "barangay_seal",
        "login_background",
        "registration_background",
    )

    def has_add_permission(self, request):
        return (
            request.user.is_superuser
            and not BarangaySettings.objects.exists()
        )

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MonthlyMeeting)
class MonthlyMeetingAdmin(admin.ModelAdmin):
    list_display = ("meeting_date", "meeting_type", "venue", "status", "prepared_by")
    list_filter = ("status", "meeting_type", "meeting_date")
    search_fields = ("venue", "presiding_officer", "secretary_name")
    readonly_fields = [field.name for field in MonthlyMeeting._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MonthlyMeetingMinutesRevision)
class MonthlyMeetingMinutesRevisionAdmin(admin.ModelAdmin):
    list_display = ("meeting", "source", "changed_by", "created_at")
    readonly_fields = [field.name for field in MonthlyMeetingMinutesRevision._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(TreasuryYearEndClosing)
class TreasuryYearEndClosingAdmin(admin.ModelAdmin):
    list_display = (
        "fiscal_year",
        "beginning_cash_on_hand",
        "ending_cash_on_hand",
        "status",
    )

    list_filter = ("status", "fiscal_year")
    search_fields = ("fiscal_year", "remarks")
    readonly_fields = [
        field.name
        for field in TreasuryYearEndClosing._meta.fields
    ]
    ordering = ("-fiscal_year",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TreasuryYearEndReopenRequest)
class TreasuryYearEndReopenRequestAdmin(admin.ModelAdmin):
    list_display = (
        "closing",
        "revision_number",
        "status",
        "requested_by",
        "reviewed_by",
        "reviewed_at",
    )
    list_filter = ("status", "closing__fiscal_year")
    search_fields = ("reason", "decision_notes")
    readonly_fields = [
        field.name
        for field in TreasuryYearEndReopenRequest._meta.fields
    ]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TreasuryOpeningBalance)
class TreasuryOpeningBalanceAdmin(admin.ModelAdmin):
    list_display = (
        "fiscal_year",
        "beginning_cash_on_hand",
        "carried_forward_from",
        "created_by",
    )

    search_fields = (
        "fiscal_year",
        "remarks",
    )

    ordering = ("-fiscal_year",)

    readonly_fields = (
        "fiscal_year",
        "beginning_cash_on_hand",
        "carried_forward_from",
        "created_by",
        "remarks",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
