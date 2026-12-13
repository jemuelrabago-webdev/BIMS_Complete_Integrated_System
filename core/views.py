from django.views.decorators.cache import never_cache
import csv
import datetime
import mimetypes
import base64
from urllib.parse import urlencode
from django.utils import timezone
import hashlib, hmac, json, uuid
from decimal import Decimal
from datetime import timedelta
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.views import LoginView
from django.db import transaction, IntegrityError
from django.db.models import Sum, Q, Prefetch, F, Case, When, Value, IntegerField
from django.http import HttpResponse, JsonResponse, FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.shortcuts import redirect
from django.views.decorators.http import require_POST
from .forms import (
    ResidentForm,
    CertificateForm,
    ResidentCertificateRequestForm,
    IncidentForm,
    TransactionForm,
    BarangaySettingsForm,
    CashManagementForm,
    CaseForm,
    CasePartyFormSet,
    CaseHearingForm,
    CaseHearingUpdateForm,
    CaseHearingAttendanceFormSet,
    CaseProceedingForm,
    CaseSettlementForm,
    CaseSettlementComplianceForm,
    CaseSummonsPrepareForm,
    CaseSummonsServiceForm,
    CaseDocumentForm,
    ConfidentialCaseNotesForm,
    HouseholdForm,
    HealthProfileForm,
    ChildHealthRecordForm,
    ChildHealthRecordLinkForm,
    ChildGuardianLinkForm,
    ChildImmunizationRecordForm,
    AssetForm,
    AssetActivityForm,
    AssetInventoryCountForm,
    AssetInventoryCountItemFormSet,
    AnnouncementForm,
    PublicTicketForm,
    CaseAssignmentForm,
    TreasuryYearEndClosingForm,
    MonthlyMeetingForm,
    MonthlyMeetingAttendeeFormSet,
    MonthlyMeetingAgendaItemFormSet,
    BarangayIDRequestForm,
    BarangayIDIssueForm,
    WalkInServiceRequestForm,
)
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
    BarangaySettings,
    CaseParty,
    CaseAssignment,
    CaseDocument,
    CaseHearing,
    CaseHearingAttendance,
    CaseProceeding,
    CaseSettlement,
    CaseSummons,
    AuditLog,
    Household,
    HealthProfile,
    ChildHealthRecord,
    ChildGuardianLink,
    ChildImmunizationRecord,
    AssetInventory,
    AssetActivity,
    AssetInventoryCount,
    AssetInventoryCountItem,
    Announcement,
    PublicIncidentTicket,
    ArchiveRecord,
    SyncOutbox,
    Notification,
    MonthlyMeeting,
    MonthlyMeetingAttendee,
    MonthlyMeetingAgendaItem,
    MonthlyMeetingMinutesRevision,
    BarangayIDApplication,
)
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from .forms import UserRegistryCreateForm, UserRegistryEditForm, ResidentAccountRegistrationForm
from .models import ResidentAccountApplication
from .notifications import notify_roles, notify_user, notify_users
from django.core.paginator import Paginator
from types import SimpleNamespace
from django.db.models import Q, Sum
from .treasury import calculate_year_end_closing
from reportlab.graphics import renderSVG
from reportlab.graphics.barcode import qr as reportlab_qr
from reportlab.graphics.shapes import Drawing

ADMIN=("System Administrator",); EXEC=("System Administrator","Punong Barangay")
SECRETARY=("System Administrator","Barangay Secretary");
RESIDENT_VIEW = (*SECRETARY, "Punong Barangay")
RESIDENT_WRITE=(*SECRETARY,"Punong Barangay");
CERT = ("System Administrator", "Barangay Secretary")
CERT_APPROVE = ("Barangay Treasurer",)
CERT_VIEW = (*CERT, *CERT_APPROVE, "Punong Barangay")
INCIDENT=(*SECRETARY,"Punong Barangay","Barangay Tanod"); FINANCE_VIEW=(*ADMIN,"Barangay Treasurer","Punong Barangay")
INCIDENT_ASSIGN = (
    "System Administrator",
    "Punong Barangay",
    "Barangay Secretary",
)
INCIDENT_MANAGE = (
    "System Administrator",
    "Punong Barangay",
    "Barangay Secretary",
)
FINANCE_ENTRY=(*ADMIN,"Barangay Treasurer"); FINANCE_APPROVE=(*ADMIN,"Punong Barangay")
CASES=(*SECRETARY,"Punong Barangay","Lupon Personnel"); ASSETS=(*ADMIN,"Barangay Treasurer"); ASSET_VIEW=(*ASSETS,"Punong Barangay")
HEALTH=(*ADMIN,"BHW"); ARCHIVE=(*ADMIN,"Barangay Secretary")
MONTHLY_MEETING_ROLES=(*SECRETARY,"Punong Barangay")
ANNOUNCEMENT_MANAGE=(*SECRETARY,"Punong Barangay")
ANNOUNCEMENT_REVIEW=(*ADMIN,"Punong Barangay")
BARANGAY_ID_MANAGE=SECRETARY
BARANGAY_ID_REVIEW=(*ADMIN,"Punong Barangay")
BARANGAY_ID_STAFF=(*SECRETARY,"Punong Barangay")

def has_role(user,*roles): return user.is_authenticated and (user.is_superuser or user.groups.filter(name__in=roles).exists())
def forbidden(request): return render(request,"core/forbidden.html",status=403)
@login_required
def barangay_settings(request):
    if not request.user.is_superuser:
        return forbidden(request)

    settings_obj, created = BarangaySettings.objects.get_or_create(pk=1)

    if request.method == "POST":
        form = BarangaySettingsForm(
            request.POST,
            request.FILES,
            instance=settings_obj,
        )

        if form.is_valid():
            form.save()
            messages.success(
                request,
                "Official Barangay information has been updated successfully."
            )
            return redirect("barangay_settings")
    else:
        form = BarangaySettingsForm(instance=settings_obj)

    return render(
        request,
        "core/barangay_settings.html",
        {"form": form},
    )
def log(request, action, obj, detail=""):
    actor=request.user if request.user.is_authenticated else None
    AuditLog.objects.create(actor=actor,action=action,model_name=obj.__class__.__name__,object_id=str(obj.pk),detail=detail,ip_address=request.META.get("REMOTE_ADDR"))
def can(request,*roles): return has_role(request.user,*roles)


CASE_SUPERVISORS = (*SECRETARY, "Punong Barangay")


def is_case_supervisor(request):
    return can(request, *CASE_SUPERVISORS)


def can_access_case(request, case):
    if is_case_supervisor(request):
        return True
    return can(request, "Lupon Personnel") and CaseAssignment.objects.filter(
        case=case,
        assigned_to=request.user,
        is_active=True,
    ).exists()


def build_case_workflow(case, *, now=None):
    """Build the next practical action for a barangay conciliation case."""
    now = now or timezone.now()
    hearings = getattr(case, "workflow_hearings", None)
    if hearings is None:
        hearings = list(
            case.hearings.prefetch_related("attendance_records").all()
        )
    parties = getattr(case, "case_parties", None)
    if parties is None:
        parties = list(case.parties.all())
    summons_records = getattr(case, "workflow_summons", None)
    if summons_records is None:
        summons_records = list(case.summons_records.all())
    proceedings = getattr(case, "workflow_proceedings", None)
    if proceedings is None:
        proceedings = list(case.proceedings.all())
    settlements = getattr(case, "workflow_settlements", None)
    if settlements is None:
        settlements = list(case.settlements.all())
    followups = getattr(case, "followup_settlements", None)
    if followups is None:
        followups = list(
            case.settlements.filter(
                outcome="SETTLED",
                compliance_status__in=["PENDING", "PARTIAL", "BREACHED"],
            ).order_by(F("compliance_deadline").asc(nulls_last=True), "-created_at")
        )

    def action(key, label, summary, url, due=None):
        return {
            "key": key,
            "label": label,
            "summary": summary,
            "url": url,
            "due": due,
        }

    current_action = None
    case_url = reverse("case_detail", args=[case.pk])
    if case.status == "CLOSED":
        current_action = action("resolved", "Case closed", "This case is finalized.", "")
    elif case.status == "SETTLED":
        pending_followups = [
            item for item in followups
            if item.compliance_status in {"PENDING", "PARTIAL", "BREACHED"}
        ]
        if pending_followups:
            followup = pending_followups[0]
            overdue = bool(followup.compliance_deadline and followup.compliance_deadline < timezone.localdate())
            current_action = action(
                "followup",
                "Agreement follow-up overdue" if overdue or followup.compliance_status == "BREACHED" else "Update agreement follow-up",
                f"{followup.get_compliance_status_display()}"
                + (
                    f" · due {followup.compliance_deadline:%b %d, %Y}"
                    if followup.compliance_deadline
                    else " · no deadline recorded"
                ),
                reverse("case_settlement_compliance", args=[followup.pk]),
                followup.compliance_deadline,
            )
        else:
            current_action = action(
                "resolved", "Agreement complete", "No agreement follow-up is pending.", ""
            )
    elif case.status == "REFERRED":
        current_action = action(
            "referral",
            "Follow up on referral",
            "Record the referral response or next step in the case outcome section.",
            f"{case_url}#case-settlements",
        )
    else:
        respondent_ids = {
            party.pk for party in parties if party.party_type == "RESPONDENT"
        }
        scheduled_future = sorted(
            [h for h in hearings if h.status == "SCHEDULED" and h.scheduled_at >= now],
            key=lambda h: h.scheduled_at,
        )
        past_scheduled = sorted(
            [h for h in hearings if h.status == "SCHEDULED" and h.scheduled_at < now],
            key=lambda h: h.scheduled_at,
            reverse=True,
        )

        if past_scheduled:
            hearing = past_scheduled[0]
            hearing_stage = hearing.hearing_type.lower()
            hearing_label = hearing.get_hearing_type_display().lower()
            current_action = action(
                hearing_stage,
                f"Record {hearing_label} result",
                f"The {hearing_label} date has passed. Record attendance and minutes, or mark it postponed or cancelled.",
                reverse("case_hearing_update", args=[hearing.pk]),
            )
        elif scheduled_future:
            hearing = scheduled_future[0]
            hearing_stage = hearing.hearing_type.lower()
            hearing_summons = [
                s for s in summons_records if s.hearing_id == hearing.pk
            ]
            prepared_respondent_ids = {s.respondent_id for s in hearing_summons}
            if respondent_ids - prepared_respondent_ids:
                current_action = action(
                    hearing_stage,
                    "Prepare respondent summons",
                    f"Prepare a summons for each respondent for the upcoming {hearing.get_hearing_type_display().lower()}.",
                    reverse("case_summons", args=[case.pk]),
                    hearing.scheduled_at,
                )
            else:
                incomplete_service = next(
                    (
                        s for s in hearing_summons
                        if s.service_status in {"PENDING", "FAILED"} or not s.return_filed_at
                    ),
                    None,
                )
                if incomplete_service:
                    current_action = action(
                        hearing_stage,
                        "Track summons service and return",
                        f"Update the service record for {incomplete_service.respondent.full_name}.",
                        reverse("case_summons_service_update", args=[incomplete_service.pk]),
                        hearing.scheduled_at,
                    )
                else:
                    current_action = action(
                        hearing_stage,
                        (
                            "Pangkat conciliation (Pakig-uli) scheduled"
                            if hearing.hearing_type == "CONCILIATION"
                            else f"{hearing.get_hearing_type_display()} scheduled"
                        ),
                        f"Next session: {hearing.scheduled_at:%b %d, %Y at %I:%M %p}.",
                        f"{case_url}#case-hearings",
                        hearing.scheduled_at,
                    )
        else:
            latest_hearing = max(hearings, key=lambda h: h.scheduled_at, default=None)
            if latest_hearing and latest_hearing.status == "COMPLETED":
                hearing_stage = latest_hearing.hearing_type.lower()
                attendance = list(latest_hearing.attendance_records.all())
                if any(item.status == "UNRECORDED" for item in attendance):
                    current_action = action(
                        hearing_stage,
                        "Complete hearing attendance",
                        "Record attendance for each complainant, respondent, and representative.",
                        reverse("case_hearing_update", args=[latest_hearing.pk]),
                    )
                elif not any(
                    proceeding.hearing_id == latest_hearing.pk
                    for proceeding in proceedings
                ):
                    current_action = action(
                        hearing_stage,
                        "Record session minutes",
                        "Add a brief record of what was discussed and what the parties agreed to do next.",
                        reverse("case_proceeding_create", args=[case.pk]),
                    )
                else:
                    latest_proceeding = max(
                        (
                            proceeding for proceeding in proceedings
                            if proceeding.hearing_id == latest_hearing.pk
                        ),
                        key=lambda proceeding: proceeding.proceeding_date,
                        default=None,
                    )
                    latest_settlement = max(
                        settlements,
                        key=lambda settlement: settlement.created_at,
                        default=None,
                    )
                    if (
                        latest_proceeding
                        and (
                            latest_settlement is None
                            or latest_settlement.created_at < latest_proceeding.created_at
                        )
                    ):
                        current_action = action(
                            "outcome",
                            "Record session outcome",
                            "Record whether the matter was settled, remains unresolved, was referred, or was withdrawn.",
                            reverse("case_settlement_create", args=[case.pk]),
                        )
                    elif (
                        latest_settlement
                        and latest_settlement.outcome == "UNSETTLED"
                        and latest_hearing.hearing_type == "MEDIATION"
                    ):
                        current_action = action(
                            "conciliation",
                            "Schedule Pangkat conciliation (Pakig-uli)",
                            "If mediation (Pagpataliwala) did not resolve the dispute, the Punong Barangay should constitute a three-member Pangkat before conciliation (Pakig-uli).",
                            reverse("case_hearing_create", args=[case.pk]),
                        )
                    elif (
                        latest_settlement
                        and latest_settlement.outcome == "UNSETTLED"
                        and latest_hearing.hearing_type == "CONCILIATION"
                    ):
                        current_action = action(
                            "conciliation",
                            "Continue Pangkat conciliation (Pakig-uli)",
                            "Schedule the next conciliation (Pakig-uli) session or record the final outcome.",
                            reverse("case_hearing_create", args=[case.pk]),
                        )
            if current_action is None:
                has_mediation = any(
                    hearing.hearing_type == "MEDIATION"
                    for hearing in hearings
                )
                last_outcome = max(
                    settlements,
                    key=lambda settlement: settlement.created_at,
                    default=None,
                )
                if not has_mediation:
                    current_action = action(
                        "mediation",
                        "Schedule mediation (Pagpataliwala) with the Punong Barangay",
                        "Start with mediation (Pagpataliwala). The parties must receive notice and appear in person, subject to lawful exceptions.",
                        reverse("case_hearing_create", args=[case.pk]),
                    )
                elif last_outcome and last_outcome.outcome == "UNSETTLED":
                    current_action = action(
                        "conciliation",
                        "Schedule Pangkat conciliation (Pakig-uli)",
                        "After unsuccessful mediation (Pagpataliwala), record the Pangkat conciliation (Pakig-uli) session and its outcome.",
                        reverse("case_hearing_create", args=[case.pk]),
                    )
                else:
                    current_action = action(
                        "mediation",
                        "Schedule the next session",
                        "Choose the next mediation or conciliation session based on the case history.",
                        reverse("case_hearing_create", args=[case.pk]),
                    )

    return {
        "next_action": current_action,
        "is_finalized": current_action["key"] == "resolved",
    }


def build_case_timeline(case, workflow):
    """Return a plain-language, record-driven case journey for the detail page."""
    hearings = list(getattr(case, "workflow_hearings", []))
    proceedings = list(getattr(case, "workflow_proceedings", []))
    settlements = list(getattr(case, "workflow_settlements", []))
    next_action = workflow.get("next_action") or {}
    active_key = next_action.get("key", "")
    latest_hearing = max(hearings, key=lambda item: item.scheduled_at, default=None)
    latest_settlement = max(settlements, key=lambda item: item.created_at, default=None)
    mediation_hearings = [item for item in hearings if item.hearing_type == "MEDIATION"]
    conciliation_hearings = [item for item in hearings if item.hearing_type == "CONCILIATION"]
    latest_mediation = max(mediation_hearings, key=lambda item: item.scheduled_at, default=None)
    latest_conciliation = max(conciliation_hearings, key=lambda item: item.scheduled_at, default=None)
    terminal = case.status in {"CLOSED", "REFERRED", "SETTLED"}

    def has_minutes(hearing):
        return bool(hearing and any(item.hearing_id == hearing.pk for item in proceedings))

    def step(number, title, status, detail, date=None):
        labels = {
            "complete": "Completed",
            "current": "Current step",
            "upcoming": "Upcoming",
            "conditional": "If needed",
            "not_required": "Not required",
        }
        return {
            "number": number,
            "title": title,
            "status": status,
            "status_label": labels[status],
            "detail": detail,
            "date": date,
        }

    filed = step(
        1,
        "Complaint filed",
        "complete",
        "The complaint and case parties are registered.",
        case.created_at,
    )

    mediation_action = active_key in {"mediation", "conference", "other"}
    if mediation_action:
        mediation_status = "current"
    elif latest_mediation and latest_mediation.status == "COMPLETED" and has_minutes(latest_mediation):
        mediation_status = "complete"
    elif terminal:
        mediation_status = "not_required"
    elif latest_mediation:
        mediation_status = "current"
    else:
        mediation_status = "current"
    mediation_detail = (
        f"Latest mediation: {latest_mediation.get_status_display().lower()}."
        if latest_mediation
        else "Begin with mediation (Pagpataliwala) led by the Punong Barangay."
    )
    mediation = step(
        2,
        "Mediation (Pagpataliwala)",
        mediation_status,
        mediation_detail,
        latest_mediation.scheduled_at if latest_mediation else None,
    )

    mediation_unresolved = bool(
        latest_settlement
        and latest_settlement.outcome == "UNSETTLED"
        and latest_hearing
        and latest_hearing.hearing_type == "MEDIATION"
    )
    if active_key == "conciliation" or (mediation_unresolved and not terminal):
        conciliation_status = "current"
    elif latest_conciliation and latest_conciliation.status == "COMPLETED" and has_minutes(latest_conciliation):
        conciliation_status = "complete"
    elif terminal:
        conciliation_status = "not_required"
    elif latest_conciliation:
        conciliation_status = "current"
    else:
        conciliation_status = "conditional"
    conciliation_detail = (
        f"Latest Pangkat session: {latest_conciliation.get_status_display().lower()}."
        if latest_conciliation
        else "If mediation does not resolve the dispute, constitute a Pangkat before scheduling conciliation (Pakig-uli)."
    )
    conciliation = step(
        3,
        "Pangkat conciliation (Pakig-uli)",
        conciliation_status,
        conciliation_detail,
        latest_conciliation.scheduled_at if latest_conciliation else None,
    )

    if active_key == "outcome":
        outcome_status = "current"
    elif latest_settlement or case.status in {"SETTLED", "REFERRED", "CLOSED"}:
        outcome_status = "complete"
    else:
        outcome_status = "upcoming"
    outcome_detail = (
        f"Recorded outcome: {latest_settlement.get_outcome_display()}."
        if latest_settlement
        else "After the session, record whether the matter was settled, unresolved, referred, or withdrawn."
    )
    outcome = step(
        4,
        "Record the outcome",
        outcome_status,
        outcome_detail,
        latest_settlement.settlement_date or latest_settlement.created_at if latest_settlement else None,
    )

    if active_key in {"followup", "referral"}:
        followup_status = "current"
    elif latest_settlement and latest_settlement.outcome == "SETTLED":
        followup_status = (
            "complete"
            if latest_settlement.compliance_status in {"COMPLIED", "NOT_APPLICABLE"}
            else "current"
        )
    elif case.status == "REFERRED":
        followup_status = "current"
    elif case.status == "CLOSED" or (latest_settlement and latest_settlement.outcome == "WITHDRAWN"):
        followup_status = "not_required"
    elif latest_settlement and latest_settlement.outcome == "UNSETTLED":
        followup_status = "conditional"
    else:
        followup_status = "upcoming"

    if latest_settlement and latest_settlement.outcome == "SETTLED":
        followup_detail = (
            f"Agreement status: {latest_settlement.get_compliance_status_display()}."
            + (
                f" Deadline: {latest_settlement.compliance_deadline:%b %d, %Y}."
                if latest_settlement.compliance_deadline
                else ""
            )
        )
        followup_date = latest_settlement.compliance_deadline or latest_settlement.settlement_date
    elif case.status == "REFERRED":
        followup_detail = "Record the referral response or next action in the outcome section."
        followup_date = None
    elif followup_status == "not_required":
        followup_detail = "No agreement follow-up is required for this closed or withdrawn case."
        followup_date = None
    else:
        followup_detail = "If an agreement is reached, record its deadline and monitor compliance here."
        followup_date = None
    followup = step(5, "Agreement follow-up / referral", followup_status, followup_detail, followup_date)

    return [filed, mediation, conciliation, outcome, followup]


def form_page(request, form, title, back_url): return render(request,"core/form.html",{"form":form,"title":title,"back_url":back_url})


class BIMSLoginView(LoginView):
    template_name = "registration/login.html"

    def form_valid(self, form):
        response = super().form_valid(form)
        self.request.session["show_notification_popup"] = True
        return response


@login_required
def notifications(request):
    items = (
        Notification.objects
        .filter(recipient=request.user)
        .select_related("actor")
        .order_by("-created_at", "-pk")[:250]
    )
    return render(
        request,
        "core/notifications.html",
        {
            "items": items,
            "unread_count": Notification.objects.filter(
                recipient=request.user,
                read_at__isnull=True,
            ).count(),
        },
    )


@login_required
@require_POST
def notifications_mark_all_read(request):
    Notification.objects.filter(
        recipient=request.user,
        read_at__isnull=True,
    ).update(read_at=timezone.now())
    messages.success(request, "All notifications were marked as read.")
    return redirect("notifications")


@login_required
def notification_open(request, pk):
    notification = get_object_or_404(
        Notification,
        pk=pk,
        recipient=request.user,
    )
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])

    target_url = notification.target_url
    if not target_url.startswith("/") or target_url.startswith("//"):
        target_url = reverse("notifications")
    return redirect(target_url)


def render_record_list(
    request,
    *,
    title,
    items,
    columns,
    search_fields=(),
    filters=(),
    page_size=25,
    **extra,
):
    search = request.GET.get("q", "").strip()[:120]
    if search and search_fields:
        search_query = Q()
        for field in search_fields:
            search_query |= Q(**{f"{field}__icontains": search})
        items = items.filter(search_query)

    list_filters = []
    selected_filters = {}
    for definition in filters:
        name = definition["name"]
        label = definition["label"]
        selected = request.GET.get(name, "").strip()
        choices = definition["choices"]
        allowed_values = {str(value) for value, _ in choices}
        if selected not in allowed_values:
            selected = ""
        if selected:
            actual_value = definition.get("value_map", {}).get(
                selected, selected
            )
            items = items.filter(**{definition.get("lookup", name): actual_value})
        selected_filters[name] = selected
        list_filters.append({
            "name": name,
            "label": label,
            "choices": [
                {
                    "value": "",
                    "label": f"All {label.lower()}",
                    "selected": not selected,
                },
                *[
                    {
                        "value": str(value),
                        "label": choice_label,
                        "selected": selected == str(value),
                    }
                    for value, choice_label in choices
                ],
            ],
        })

    result_count = items.count()
    page_obj = Paginator(items, page_size).get_page(
        request.GET.get("page", 1)
    )
    decorate_page = extra.pop("decorate_page", None)
    if decorate_page:
        decorate_page(page_obj.object_list)
    context = {
        "title": title,
        "items": page_obj,
        "columns": columns,
        "search": search,
        "list_url": extra.pop("list_url", None),
        "list_filters": list_filters,
        "selected_filters": selected_filters,
        "result_count": result_count,
        "page_obj": page_obj,
    }
    context.update(extra)
    return render(request, "core/list.html", context)


@login_required
def dashboard(request):
    notify_due_urgent_announcement_residents()
    from .fiscal_year import get_active_fiscal_year

    active_year = get_active_fiscal_year()

    can_view_residents = can(request, *RESIDENT_VIEW)
    can_view_certificates = can(request, *CERT_VIEW)
    is_certificate_oversight = (
        can(request, "Punong Barangay")
        and not can(request, *CERT, *CERT_APPROVE)
    )
    can_view_incidents = can(request, *INCIDENT)
    can_view_cases = can(request, *CASES)
    can_view_finance = can(request, *FINANCE_VIEW)
    can_view_assets = can(request, *ASSET_VIEW)
    can_view_health = can(request, *HEALTH)
    can_view_audit = can(request, *EXEC)
    can_view_announcements = can(
        request,
        *ANNOUNCEMENT_MANAGE,
        *ANNOUNCEMENT_REVIEW,
    )
    can_review_announcements = can(request, *ANNOUNCEMENT_REVIEW)
    can_view_barangay_ids = can(request, *BARANGAY_ID_STAFF)
    can_prepare_barangay_ids = can(request, *BARANGAY_ID_MANAGE)
    can_review_barangay_ids = can(request, *BARANGAY_ID_REVIEW)
    can_view_households = can_view_residents
    can_view_child_registry = can_view_health or can_view_residents
    can_view_monthly_meetings = can(request, *MONTHLY_MEETING_ROLES)
    can_manage_monthly_meetings = can(request, *SECRETARY)
    is_monthly_meeting_reviewer = can(request, "Punong Barangay")
    can_enter_finance = can(request, *FINANCE_ENTRY)
    can_approve_finance = can(request, *FINANCE_APPROVE)

    can_manage_resident_applications = (
        request.user.is_superuser
        or request.user.groups.filter(
            name__in=[
                "System Administrator",
                "Barangay Secretary",
            ]
        ).exists()
    )

    ctx = {
        "active_fiscal_year": active_year,
        "can_view_residents": can_view_residents,
        "can_view_certificates": can_view_certificates,
        "is_certificate_oversight": is_certificate_oversight,
        "can_view_incidents": can_view_incidents,
        "can_view_cases": can_view_cases,
        "can_view_finance": can_view_finance,
        "can_view_assets": can_view_assets,
        "can_view_health": can_view_health,
        "can_view_households": can_view_households,
        "can_view_child_registry": can_view_child_registry,
        "can_view_monthly_meetings": can_view_monthly_meetings,
        "can_manage_monthly_meetings": can_manage_monthly_meetings,
        "is_monthly_meeting_reviewer": is_monthly_meeting_reviewer,
        "can_enter_finance": can_enter_finance,
        "can_approve_finance": can_approve_finance,
        "can_add_resident": can(request, *RESIDENT_WRITE),
        "can_view_audit": can_view_audit,
        "can_view_announcements": can_view_announcements,
        "can_review_announcements": can_review_announcements,
        "can_view_barangay_ids": can_view_barangay_ids,
        "can_manage_resident_applications": (
            can_manage_resident_applications
        ),
    }

    # RESIDENT SELF-SERVICE DASHBOARD
    ctx["can_view_my_certificates"] = False
    ctx["my_certificate_count"] = 0
    ctx["my_pending_certificates"] = 0
    ctx["can_view_my_children"] = False
    ctx["my_child_count"] = 0
    ctx["can_view_my_barangay_ids"] = False
    ctx["my_barangay_id_count"] = 0

    resident_application = (
        ResidentAccountApplication.objects
        .select_related("resident")
        .filter(user=request.user)
        .first()
    )

    resident_portal_roles = (
        *ADMIN,
        *EXEC,
        *SECRETARY,
        *RESIDENT_VIEW,
        *CERT_APPROVE,
        *INCIDENT,
        *FINANCE_VIEW,
        *CASES,
        *ASSETS,
        *HEALTH,
        *ARCHIVE,
    )
    is_staff_dashboard_user = (
        request.user.is_superuser
        or request.user.groups.filter(name__in=resident_portal_roles).exists()
    )

    if not is_staff_dashboard_user:
        ctx["is_resident_portal"] = True
        ctx["resident_portal_record"] = (
            resident_application.resident
            if resident_application and resident_application.resident_id
            else None
        )

        if not resident_application:
            ctx["resident_portal_status"] = (
                "This account is not linked to a resident application yet. "
                "Contact barangay staff to complete resident account setup."
            )
        elif resident_application.status == ResidentAccountApplication.STATUS_PENDING:
            ctx["resident_portal_status"] = (
                "Your resident account application is waiting for barangay review."
            )
        elif resident_application.status == ResidentAccountApplication.STATUS_REJECTED:
            ctx["resident_portal_status"] = (
                "Your resident account application was not approved. "
                "Contact the Barangay Secretary for assistance."
            )
        elif not resident_application.resident_id:
            ctx["resident_portal_status"] = (
                "Your account is approved. Barangay staff still need to link "
                "it to a resident record."
            )
        elif resident_application.resident.status == "PENDING":
            ctx["resident_portal_status"] = (
                "Your resident record is linked and waiting for verification."
            )
        elif resident_application.resident.status != "ACTIVE":
            ctx["resident_portal_status"] = (
                "Your resident record is not active. Contact barangay staff "
                "for assistance."
            )
        else:
            ctx["resident_portal_status"] = (
                "Your resident account is active and verified."
            )

    if (
        not is_staff_dashboard_user
        and resident_application
        and resident_application.status == ResidentAccountApplication.STATUS_APPROVED
        and resident_application.resident_id
        and resident_application.resident.status == "ACTIVE"
    ):
        my_certificates = CertificateRequest.objects.filter(
            resident=resident_application.resident,
            created_at__year=active_year,
        )

        ctx["can_view_my_certificates"] = True
        ctx["my_certificate_count"] = my_certificates.count()

        ctx["my_pending_certificates"] = (
            my_certificates.filter(
                status__in=["SUBMITTED", "REVIEW"]
            ).count()
        )
        ctx["can_view_my_children"] = True
        ctx["my_child_count"] = ChildGuardianLink.objects.filter(
            account_application=resident_application,
            is_active=True,
        ).count()
        ctx["can_view_my_barangay_ids"] = True
        ctx["my_barangay_id_count"] = BarangayIDApplication.objects.filter(
            account_application=resident_application,
        ).count()
    elif is_staff_dashboard_user:
        ctx["is_resident_portal"] = False

    # RESIDENT COUNTS
    # Permanent resident records are NOT filtered by fiscal year.
    if can_view_residents:
        ctx["resident_count"] = Resident.objects.filter(
            status="ACTIVE"
        ).count()

        ctx["pending_residents"] = Resident.objects.filter(
            status="PENDING"
        ).count()

    if can_view_households:
        ctx["household_count"] = Household.objects.count()

    if can_view_child_registry:
        ctx["child_registry_count"] = ChildHealthRecord.objects.count()

    # CERTIFICATE COUNTS
    if can_view_certificates:
        ctx["pending_certificates"] = (
            CertificateRequest.objects.filter(
                created_at__year=active_year,
                status__in=["SUBMITTED", "REVIEW"],
            ).count()
        )

    # INCIDENT COUNTS
    if can_view_incidents:
        ctx["open_incidents"] = (
            Incident.objects.filter(
                incident_date__year=active_year
            )
            .exclude(status="CLOSED")
            .count()
        )

        ctx["pending_tickets"] = (
            PublicIncidentTicket.objects.filter(
                created_at__year=active_year,
                status="SUBMITTED",
            ).count()
        )

    # CASE COUNTS
    if can_view_cases:
        case_scope = BarangayCase.objects.all()
        if not is_case_supervisor(request):
            case_scope = case_scope.filter(
                assignments__assigned_to=request.user,
                assignments__is_active=True,
            ).distinct()
        open_case_statuses = ["FILED", "SCHEDULED", "IN_PROGRESS", "REFERRED"]
        ctx["open_cases"] = case_scope.filter(
            status__in=open_case_statuses
        ).count()
        now = timezone.now()
        ctx["upcoming_case_hearings"] = CaseHearing.objects.filter(
            case__in=case_scope,
            status="SCHEDULED",
            scheduled_at__gte=now,
            scheduled_at__lt=now + timedelta(days=8),
        ).count()

    # TODAY'S DATE
    today = timezone.localdate()

    # Child immunization worklist counts use BHW-entered next due dates.
    if can_view_health:
        due_window_end = today + timedelta(days=30)
        immunizations_with_due_date = ChildImmunizationRecord.objects.filter(
            next_due_date__isnull=False
        )
        ctx["overdue_child_immunizations"] = immunizations_with_due_date.filter(
            next_due_date__lt=today
        ).count()
        ctx["upcoming_child_immunizations"] = immunizations_with_due_date.filter(
            next_due_date__gte=today,
            next_due_date__lte=due_window_end,
        ).count()

    # FINANCE DASHBOARD
    if can_view_finance:

        # Today's regular collections
        today_collections = (
            FinancialTransaction.objects.filter(
                transaction_date=today,
                transaction_date__year=active_year,
                kind="COLLECTION",
                status__in=["POSTED", "RECONCILED"],
            )
            .exclude(
                description__startswith="Certificate Fee"
            )
            .aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00")
        )

        # Today's positive adjustments
        today_adjustments = (
            FinancialTransaction.objects.filter(
                transaction_date=today,
                transaction_date__year=active_year,
                kind="ADJUSTMENT",
                status__in=["POSTED", "RECONCILED"],
                amount__gt=0,
            )
            .aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00")
        )

        # Today's paid certificate fees
        today_certificate_fees = (
            CertificateRequest.objects.filter(
                payment_received_at__date=today,
                payment_received_at__year=active_year,
                fee_amount__gt=0,
                status__in=["APPROVED", "ISSUED"],
            )
            .aggregate(total=Sum("fee_amount"))["total"]
            or Decimal("0.00")
        )

        ctx["today_collections"] = (
            today_collections
            + today_adjustments
            + today_certificate_fees
        )

    # ASSET INVENTORY
    # Continuing inventory remains available across years.
    if can_view_assets:
        ctx["asset_count"] = (
            AssetInventory.objects.exclude(
                status="DISPOSED"
            ).count()
        )

    if can_view_announcements:
        ctx["published_announcement_count"] = Announcement.objects.filter(
            workflow_status="APPROVED",
            published=True,
        ).filter(
            Q(publish_from__isnull=True) | Q(publish_from__lte=timezone.now())
        ).filter(
            Q(publish_until__isnull=True) | Q(publish_until__gte=timezone.now())
        ).count()

    if can_view_monthly_meetings:
        meetings = MonthlyMeeting.objects.all()
        ctx["meeting_draft_count"] = meetings.filter(
            status__in=["DRAFT", "CHANGES_REQUESTED"]
        ).count()
        ctx["meeting_review_count"] = meetings.filter(
            status="FOR_REVIEW"
        ).count()

    # RESIDENT ACCOUNT APPLICATIONS
    if can_manage_resident_applications:

        ctx["pending_resident_applications"] = ResidentAccountApplication.objects.filter(
            status=ResidentAccountApplication.STATUS_PENDING,
        ).count()

        ctx["unlinked_approved_applications"] = (
            ResidentAccountApplication.objects.filter(
                status=ResidentAccountApplication.STATUS_APPROVED,
                resident__isnull=True,
            ).count()
        )

    # RECENT AUDIT LOGS
    if can_view_audit:
        ctx["recent_audit"] = (
            AuditLog.objects.filter(
                timestamp__year=active_year
            )
            .select_related("actor")[:8]
        )

    # Treasury workflow cards are role-aware: approvers see the organization-wide
    # verification queues, while entry users see their own submitted work.
    if can_view_finance:
        active_year_financials = FinancialTransaction.objects.filter(
            transaction_date__year=active_year,
            status="DRAFT",
        )
        active_year_cash_entries = CashManagement.objects.filter(
            transaction_date__year=active_year,
            status="PENDING",
        )
        if can_approve_finance:
            ctx["pending_financial_approvals"] = active_year_financials.count()
            ctx["pending_cash_verifications"] = active_year_cash_entries.count()
            ctx["pending_year_end_approvals"] = TreasuryYearEndClosing.objects.filter(
                fiscal_year=active_year,
                status="DRAFT",
            ).count()
        if can_enter_finance:
            ctx["my_financial_drafts"] = active_year_financials.filter(
                entered_by=request.user
            ).count()
            ctx["my_cash_entries_pending"] = active_year_cash_entries.filter(
                entered_by=request.user
            ).count()

    ctx["unread_dashboard_notifications"] = Notification.objects.filter(
        recipient=request.user,
        read_at__isnull=True,
    ).count()

    # Cards are built only for modules this account can access. Keeping them
    # together makes the staff dashboard consistent across roles.
    dashboard_cards = []

    def add_dashboard_card(label, value, description, url, icon, color=""):
        dashboard_cards.append({
            "label": label,
            "value": value,
            "description": description,
            "url": url,
            "icon": icon,
            "color": color,
        })

    if can_view_residents:
        add_dashboard_card("Active Residents", ctx.get("resident_count", 0), "Verified resident records.", reverse("residents"), "👥", "green")
        add_dashboard_card("Pending Resident Review", ctx.get("pending_residents", 0), "Resident records awaiting verification.", reverse("residents") + "?status=PENDING", "📝", "orange")
        add_dashboard_card("Households", ctx.get("household_count", 0), "Registered household records.", reverse("households"), "🏠", "")

    if can_view_child_registry:
        add_dashboard_card("Child Registry", ctx.get("child_registry_count", 0), "Children recorded in the barangay registry.", reverse("child_health_records"), "👶", "green")

    if can_manage_resident_applications:
        add_dashboard_card("Pending Resident Applications", ctx.get("pending_resident_applications", 0), "Accounts waiting for staff review.", reverse("resident_application_list") + "?status=PENDING", "📥", "orange")
        add_dashboard_card("Approved Accounts to Link", ctx.get("unlinked_approved_applications", 0), "Approved accounts not yet linked to a resident record.", reverse("resident_application_list") + "?status=APPROVED", "🔗", "gold")

    if can_view_certificates:
        if is_certificate_oversight:
            add_dashboard_card("Certificate Requests for Oversight", ctx.get("pending_certificates", 0), "Requests awaiting staff processing.", reverse("certificates"), "📄", "gold")
        else:
            add_dashboard_card("Pending Certificates", ctx.get("pending_certificates", 0), "Requests awaiting processing.", reverse("certificates"), "📄", "gold")

    if can_prepare_barangay_ids:
        add_dashboard_card(
            "Barangay IDs to Review",
            BarangayIDApplication.objects.filter(status="SUBMITTED").count(),
            "Resident ID applications waiting for Secretary review.",
            reverse("barangay_ids") + "?status=SUBMITTED",
            "🪪",
            "gold",
        )
    if can_review_barangay_ids:
        add_dashboard_card(
            "Barangay IDs for Approval",
            BarangayIDApplication.objects.filter(status="IN_REVIEW").count(),
            "ID applications waiting for independent approval.",
            reverse("barangay_ids") + "?status=IN_REVIEW",
            "🪪",
            "orange",
        )

    if can_view_incidents:
        add_dashboard_card("Open Incidents", ctx.get("open_incidents", 0), "Reports still requiring follow-up.", reverse("incidents"), "🚨", "orange")
        add_dashboard_card("Public Tickets to Review", ctx.get("pending_tickets", 0), "New reports submitted through the public portal.", reverse("public_tickets") + "?status=SUBMITTED", "📬", "purple")

    if can_view_cases:
        add_dashboard_card("Open Cases", ctx.get("open_cases", 0), "Active cases in your authorized case queue.", reverse("cases") + "?queue=attention", "⚖️", "purple")
        add_dashboard_card("Hearings This Week", ctx.get("upcoming_case_hearings", 0), "Scheduled within the next 7 days.", reverse("cases") + "?queue=attention", "🗓️", "gold")

    if can_view_finance:
        add_dashboard_card("Today's Collections", f"₱{ctx.get('today_collections', Decimal('0.00')):,.2f}", "Posted collections and paid certificate fees today.", reverse("finance"), "💰", "green")
        if can_approve_finance:
            add_dashboard_card("Transactions Awaiting Approval", ctx.get("pending_financial_approvals", 0), "Treasury entries waiting for your approval.", reverse("finance") + "#approval", "⏳", "orange")
            add_dashboard_card("Cash Entries to Verify", ctx.get("pending_cash_verifications", 0), "Deposits or deductions waiting for verification.", reverse("finance") + "#cash", "🏦", "orange")
            add_dashboard_card("Year-End Closings to Review", ctx.get("pending_year_end_approvals", 0), "Draft fiscal-year closings waiting for approval.", reverse("finance") + "#closing", "📅", "gold")
        if can_enter_finance:
            add_dashboard_card("My Entries Awaiting Approval", ctx.get("my_financial_drafts", 0), "Your treasury entries not yet posted.", reverse("my_transactions"), "🧾", "gold")
            add_dashboard_card("My Cash Entries Awaiting Verification", ctx.get("my_cash_entries_pending", 0), "Your deposits or deductions not yet verified.", reverse("my_transactions"), "⏰", "orange")

    if can_view_assets:
        add_dashboard_card("Active Assets", ctx.get("asset_count", 0), "Inventory excluding disposed assets.", reverse("assets"), "📦", "purple")

    if can_view_health:
        add_dashboard_card("Immunizations Overdue", ctx.get("overdue_child_immunizations", 0), "Children with a past recorded due date.", reverse("child_immunization_records") + "?due=overdue", "💉", "orange")
        add_dashboard_card("Immunizations Due Soon", ctx.get("upcoming_child_immunizations", 0), "Due within the next 30 days.", reverse("child_immunization_records") + "?due=upcoming", "🗓️", "gold")

    if can_manage_monthly_meetings:
        add_dashboard_card("Meeting Drafts / Changes", ctx.get("meeting_draft_count", 0), "Minutes still being prepared or returned for changes.", reverse("monthly_meetings"), "📋", "gold")
    if is_monthly_meeting_reviewer:
        add_dashboard_card("Meeting Minutes to Review", ctx.get("meeting_review_count", 0), "Minutes waiting for your review.", reverse("monthly_meetings") + "?status=FOR_REVIEW", "✅", "orange")

    if can_view_announcements:
        add_dashboard_card("Published Announcements", ctx.get("published_announcement_count", 0), "Current public notices.", reverse("announcements"), "📢", "")
    if can_review_announcements:
        announcements_for_review = Announcement.objects.filter(
            workflow_status="FOR_REVIEW"
        ).count()
        add_dashboard_card("Announcements to Review", announcements_for_review, "Notices waiting for your decision.", reverse("announcements") + "?status=FOR_REVIEW", "📢", "orange")
    if can_view_audit:
        add_dashboard_card("Audit Activity This Year", AuditLog.objects.filter(timestamp__year=active_year).count(), "Recorded system actions for the active year.", reverse("audit_log"), "🛡️", "purple")

    add_dashboard_card("Unread Notifications", ctx["unread_dashboard_notifications"], "Updates and actions assigned to your account.", reverse("notifications"), "🔔", "gold")
    ctx["dashboard_cards"] = dashboard_cards

    # RENDER DASHBOARD
    return render(
        request,
        "core/dashboard.html",
        ctx,
    )

@login_required
def residents(request):
    if not can(request, *RESIDENT_VIEW):
        return forbidden(request)

    # Existing search and filters
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    purok = request.GET.get("purok", "").strip()

    # New filters
    sex = request.GET.get("sex", "").strip()
    civil_status = request.GET.get("civil_status", "").strip()
    occupation = request.GET.get("occupation", "").strip()

    # Resident Registry summary counts (independent of active filters)
    all_residents = Resident.objects.all()

    resident_summary = {
        "total": all_residents.count(),
        "pending": all_residents.filter(status="PENDING").count(),
        "active": all_residents.filter(status="ACTIVE").count(),
        "inactive": all_residents.filter(status="INACTIVE").count(),
        "archived": all_residents.filter(status="ARCHIVED").count(),
    }

    # Get existing Purok/Sitio values from the database
    purok_choices = (
        Resident.objects
        .exclude(sitio_purok__isnull=True)
        .exclude(sitio_purok__exact="")
        .values_list("sitio_purok", flat=True)
        .distinct()
        .order_by("sitio_purok")
    )

    # Start with all resident records
    qs = Resident.objects.all()

    # Search residents by name, household, area, contact, or address
    if q:
        qs = qs.filter(
            Q(first_name__icontains=q)
            | Q(middle_name__icontains=q)
            | Q(last_name__icontains=q)
            | Q(suffix__icontains=q)
            | Q(household_no__icontains=q)
            | Q(sitio_purok__icontains=q)
            | Q(contact_number__icontains=q)
            | Q(address__icontains=q)
        )

    # Filter by Purok/Sitio
    if purok in purok_choices:
        qs = qs.filter(sitio_purok=purok)
    else:
        purok = ""

    # Filter by resident status
    valid_statuses = {value for value, label in Resident.STATUS}

    if status in valid_statuses:
        qs = qs.filter(status=status)
    else:
        status = ""

    # Filter by sex
    valid_sexes = {
        value for value, label in Resident.SEX_CHOICES
    }

    if sex in valid_sexes:
        qs = qs.filter(sex=sex)
    else:
        sex = ""

    # Filter by civil status
    valid_civil_statuses = {
        value for value, label in Resident.CIVIL_STATUS_CHOICES
    }

    if civil_status in valid_civil_statuses:
        qs = qs.filter(civil_status=civil_status)
    else:
        civil_status = ""

    # Filter by occupation
    valid_occupations = {
        value for value, label in Resident.OCCUPATION_CHOICES
    }

    if occupation in valid_occupations:
        qs = qs.filter(occupation=occupation)
    else:
        occupation = ""

    # Custom age range filtering
    min_age = request.GET.get("min_age", "").strip()
    max_age = request.GET.get("max_age", "").strip()

    today = timezone.localdate()

    if min_age.isdigit():
        min_age = int(min_age)
        min_birth_date = today.replace(
            year=today.year - min_age - 1
        ) + timedelta(days=1)
        qs = qs.filter(birth_date__lte=min_birth_date)

    else:
        min_age = ""

    if max_age.isdigit():
        max_age = int(max_age)
        max_birth_date = today.replace(
            year=today.year - max_age
        )
        qs = qs.filter(birth_date__gte=max_birth_date)

    else:
        max_age = ""

    # Paginate filtered results
    paginator = Paginator(
        qs.order_by("last_name", "first_name"),
        25
    )

    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "core/residents.html",
        {
            "items": page_obj.object_list,
            "page_obj": page_obj,

            # Existing search and filters
            "q": q,
            "status": status,
            "status_choices": Resident.STATUS,
            "purok": purok,
            "purok_choices": purok_choices,

            # New filters and choices
            "sex": sex,
            "sex_choices": Resident.SEX_CHOICES,

            "civil_status": civil_status,
            "civil_status_choices": Resident.CIVIL_STATUS_CHOICES,

            "occupation": occupation,
            "occupation_choices": Resident.OCCUPATION_CHOICES,

            # Existing permissions and summary
            "can_write": can(request, *RESIDENT_WRITE),
            "resident_summary": resident_summary,
            "min_age": min_age,
            "max_age": max_age,
        },
    )

@login_required
def resident_create(request):
    if not can(request,*RESIDENT_WRITE): return forbidden(request)
    form=ResidentForm(request.POST or None)
    if request.method=="POST" and form.is_valid():
        obj=form.save(commit=False); obj.created_by=request.user; obj.status="PENDING"; obj.save(); log(request,"CREATE",obj,"Resident profile created; awaiting verification")
        notify_roles(
            SECRETARY,
            actor=request.user,
            title="Resident record needs verification",
            message=f"{obj} was added as a pending resident record and needs review.",
            target_url=reverse("residents"),
            category="action",
            related_object=obj,
        )
        messages.success(request,"Resident record saved."); return redirect("residents")
    return form_page(request,form,"Add resident","residents")
@login_required
def resident_edit(request,pk):
    if not can(request,*RESIDENT_WRITE): return forbidden(request)
    obj=get_object_or_404(Resident,pk=pk); form=ResidentForm(request.POST or None,instance=obj)
    if request.method=="POST" and form.is_valid(): obj=form.save(); log(request,"UPDATE",obj,"Resident profile updated"); messages.success(request,"Resident record updated."); return redirect("residents")
    return form_page(request,form,"Edit resident","residents")

@login_required
@require_POST
def resident_activate(request, pk):
    if not can(request, *RESIDENT_WRITE):
        return forbidden(request)

    obj = get_object_or_404(Resident, pk=pk)

    if obj.status == "ARCHIVED":
        messages.error(
            request,
            "Archived residents must be restored through the Archives module."
        )
        return redirect("residents")

    if obj.status == "ACTIVE":
        messages.info(request, "This resident is already active.")
        return redirect("residents")

    if obj.status not in ("PENDING", "INACTIVE"):
        messages.error(
            request,
            "This resident's status does not allow activation."
        )
        return redirect("residents")

    previous_status = obj.status
    obj.status = "ACTIVE"
    obj.save(update_fields=["status", "updated_at"])

    if previous_status == "INACTIVE":
        log(
            request,
            "REACTIVATE",
            obj,
            "Previously inactive resident reactivated by authorized staff."
        )
        messages.success(
            request,
            "Resident successfully reactivated."
        )
    else:
        log(
            request,
            "ACTIVATE",
            obj,
            "Pending resident record verified and activated."
        )
        messages.success(
            request,
            "Resident record verified and activated."
        )

    linked_application_users = list(
        ResidentAccountApplication.objects.filter(
            resident=obj,
            status=ResidentAccountApplication.STATUS_APPROVED,
        ).select_related("user").values_list("user", flat=True)
    )
    users_to_notify = list(
        User.objects.filter(pk__in=linked_application_users, is_active=True)
    )
    if obj.created_by_id:
        users_to_notify.append(obj.created_by)
    notify_users(
        users_to_notify,
        actor=request.user,
        title="Resident record verified",
        message=f"{obj} is now active and verified in the resident registry.",
        target_url=reverse("residents"),
        category="decision",
        related_object=obj,
    )

    return redirect("residents")


@login_required
@require_POST
def resident_deactivate(request, pk):
    if not can(request, *RESIDENT_WRITE):
        return forbidden(request)

    obj = get_object_or_404(Resident, pk=pk)

    if obj.status == "ARCHIVED":
        messages.error(
            request,
            "Archived resident records cannot be deactivated again.",
        )
    elif obj.status == "INACTIVE":
        messages.info(request, "This resident is already inactive.")
    else:
        obj.status = "INACTIVE"
        obj.save(update_fields=["status", "updated_at"])
        log(
            request,
            "DEACTIVATE",
            obj,
            "Resident soft-deactivated; original record retained.",
        )
        messages.success(request, "Resident marked inactive.")

    return redirect("residents")


@login_required
def certificates(request):
    if not can(request, *CERT_VIEW):
        return forbidden(request)

    from .fiscal_year import get_active_fiscal_year

    active_year = get_active_fiscal_year()

    is_treasurer = request.user.groups.filter(
        name__in=CERT_APPROVE
    ).exists()

    is_certificate_staff = can(request, *CERT)

    # Get filter values.
    search = request.GET.get("q", "").strip()
    selected_type = request.GET.get("certificate_type", "").strip()
    selected_status = request.GET.get("status", "").strip()

    # Get certificate requests for the active fiscal year.
    qs = CertificateRequest.objects.select_related(
        "resident",
        "requested_by",
    ).filter(
        created_at__year=active_year
    )

    # Search resident name, requester, purpose, or serial number.
    if search:
        qs = qs.filter(
            Q(resident__first_name__icontains=search)
            | Q(resident__middle_name__icontains=search)
            | Q(resident__last_name__icontains=search)
            | Q(requested_by__first_name__icontains=search)
            | Q(requested_by__last_name__icontains=search)
            | Q(requested_by__username__icontains=search)
            | Q(purpose__icontains=search)
            | Q(serial_number__icontains=search)
        )

    # Filter by certificate type.
    valid_types = {
        value for value, label in CertificateRequest.TYPES
    }

    if selected_type in valid_types:
        qs = qs.filter(certificate_type=selected_type)
    else:
        selected_type = ""

    # Filter by certificate status.
    valid_statuses = {
        value for value, label in CertificateRequest.STATUS
    }

    if selected_status in valid_statuses:
        qs = qs.filter(status=selected_status)
    else:
        selected_status = ""

    # Paginate the complete result set so older requests remain reachable.
    paginator = Paginator(qs.order_by("-created_at", "-pk"), 25)
    page_obj = paginator.get_page(request.GET.get("page"))
    items = page_obj.object_list

    return render(
        request,
        "core/certificates.html",
        {
            "items": items,
            "page_obj": page_obj,
            "is_treasurer": is_treasurer,
            "is_certificate_staff": is_certificate_staff,
            "is_certificate_oversight": (
                can(request, "Punong Barangay")
                and not is_treasurer
                and not is_certificate_staff
            ),
            "certificate_types": CertificateRequest.TYPES,
            "certificate_statuses": CertificateRequest.STATUS,
            "search": search,
            "selected_type": selected_type,
            "selected_status": selected_status,
            "result_count": paginator.count,
            "active_fiscal_year": active_year,
        },
    )

@login_required
def certificate_print(request, pk):
    if not can(request, *CERT):
        return forbidden(request)

    certificate = get_object_or_404(
        CertificateRequest.objects.select_related(
            "resident", "approved_by"
        ),
        pk=pk,
        status="ISSUED",
    )
    if (
        certificate.certificate_type in {"RESIDENCY", "INDIGENCY", "CLEARANCE"}
        and not certificate.resident_id
    ):
        messages.error(
            request,
            "This certificate needs a linked resident record before it can be printed.",
        )
        return redirect("certificates")

    barangay_settings = BarangaySettings.objects.filter(
        pk=1
    ).first()
    secretary_user = get_user_model().objects.filter(
        groups__name="Barangay Secretary",
        is_active=True,
    ).order_by("pk").first()

    return render(
        request,
        "core/certificate_print.html",
        {
            "certificate": certificate,
            "barangay_settings": barangay_settings,
            "secretary_user": secretary_user,
        },
    )

@login_required
def certificate_receipt(request, pk):
    certificate = get_object_or_404(
        CertificateRequest.objects.select_related(
            "resident",
            "payment_received_by",
        ),
        pk=pk,
        payment_received_at__isnull=False,
        receipt_number__isnull=False,
    )

    if not has_role(
        request.user,
        "Barangay Treasurer",
        "Barangay Secretary",
    ):
        return forbidden(request)

    barangay_settings = BarangaySettings.objects.filter(
        pk=1
    ).first()

    return render(
        request,
        "core/certificate_receipt.html",
        {
            "certificate": certificate,
            "barangay_settings": barangay_settings,
        },
    )
@login_required
def certificate_create(request):
    if not can(request,*CERT): return forbidden(request)
    form=CertificateForm(request.POST or None)
    if request.method=="POST" and form.is_valid():
        obj=form.save(commit=False); obj.requested_by=request.user; obj.request_channel="STAFF"; obj.save(); log(request,"CREATE",obj,"Certificate request submitted")
        notify_roles(
            CERT_APPROVE,
            actor=request.user,
            title="Certificate request needs review",
            message=f"{obj.get_certificate_type_display()} for {obj.resident} is awaiting Treasurer review.",
            target_url=reverse("certificates"),
            category="action",
            related_object=obj,
        )
        messages.success(request,"Request submitted."); return redirect("certificates")
    return form_page(request,form,"New certificate request","certificates")


def _can_manage_walk_in_services(request):
    return can(request, *CERT) or can(request, *BARANGAY_ID_MANAGE)


@login_required
def walkin_resident_search(request):
    if not _can_manage_walk_in_services(request):
        return JsonResponse({"results": []}, status=403)

    query = request.GET.get("q", "").strip()
    if len(query) < 2:
        return JsonResponse({"results": []})

    resident_query = Resident.objects.filter(
        status__in=["ACTIVE", "PENDING", "INACTIVE", "ARCHIVED"]
    )
    for term in query.split():
        resident_query = resident_query.filter(
            Q(first_name__icontains=term)
            | Q(middle_name__icontains=term)
            | Q(last_name__icontains=term)
            | Q(suffix__icontains=term)
            | Q(household_no__icontains=term)
            | Q(sitio_purok__icontains=term)
            | Q(address__icontains=term)
        )
    residents = list(resident_query.order_by("last_name", "first_name")[:12])
    current_ids = {
        item.resident_id: item
        for item in BarangayIDApplication.objects.filter(
            resident_id__in=[resident.pk for resident in residents],
            status="ISSUED",
            is_current=True,
        ).order_by("-issued_at", "-pk")
    }
    results = []
    for resident in residents:
        current_id = current_ids.get(resident.pk)
        results.append(
            {
                "id": resident.pk,
                "name": " ".join(
                    part
                    for part in [
                        resident.first_name,
                        resident.middle_name,
                        resident.last_name,
                        resident.suffix,
                    ]
                    if part
                ),
                "birth_date": resident.birth_date.isoformat() if resident.birth_date else "",
                "area": resident.sitio_purok or resident.address[:90],
                "status": resident.status,
                "status_label": resident.get_status_display(),
                "has_current_id": bool(current_id),
                "current_id_expired": bool(
                    current_id
                    and current_id.valid_until
                    and current_id.valid_until < timezone.localdate()
                ),
            }
        )
    return JsonResponse({"results": results})


@login_required
def walkin_service_request_new(request):
    if not _can_manage_walk_in_services(request):
        return forbidden(request)

    form = WalkInServiceRequestForm(request.POST or None)
    selected_resident = None

    if request.method == "POST" and form.is_valid():
        is_new_resident = form.cleaned_data["register_new_resident"]
        if not is_new_resident:
            selected_resident = Resident.objects.filter(
                pk=form.cleaned_data["resident_id"],
                status__in=["ACTIVE", "PENDING", "INACTIVE", "ARCHIVED"],
            ).first()
            if not selected_resident:
                form.add_error(
                    "resident_id",
                    "That resident record is unavailable. Search again and select a current record.",
                )
            elif selected_resident.status == "INACTIVE":
                form.add_error(
                    "resident_id",
                    "This resident record is inactive. Reactivate it before accepting a new request.",
                )
            elif selected_resident.status == "ARCHIVED":
                form.add_error(
                    "resident_id",
                    "This resident is archived. Restore the record through Archives before accepting a request.",
                )

        service = form.cleaned_data["service"]
        current_id = None
        if service == "BARANGAY_ID" and selected_resident:
            current_id = BarangayIDApplication.objects.filter(
                resident=selected_resident,
                status="ISSUED",
                is_current=True,
            ).first()
            request_type = form.cleaned_data["request_type"]
            if request_type == "NEW" and current_id:
                form.add_error(
                    "request_type",
                    "This resident already has a current ID. Choose renewal or replacement.",
                )
            elif request_type in {"RENEWAL", "REPLACEMENT"} and not current_id:
                form.add_error(
                    "request_type",
                    "A current Barangay ID is required for renewal or replacement.",
                )
            elif (
                current_id
                and current_id.valid_until
                and current_id.valid_until < timezone.localdate()
                and request_type == "REPLACEMENT"
            ):
                form.add_error(
                    "request_type",
                    "This ID has expired. Submit a renewal request instead.",
                )

            if selected_resident and BarangayIDApplication.objects.filter(
                resident=selected_resident,
                status__in=["SUBMITTED", "IN_REVIEW", "APPROVED"],
            ).exists():
                form.add_error(
                    "request_type",
                    "An open ID request already exists for this resident.",
                )
        elif service == "BARANGAY_ID" and is_new_resident:
            if form.cleaned_data["request_type"] != "NEW":
                form.add_error(
                    "request_type",
                    "A newly registered resident can only request a new ID.",
                )

        if not form.errors:
            try:
                with transaction.atomic():
                    if is_new_resident:
                        selected_resident = Resident.objects.create(
                            first_name=form.cleaned_data["first_name"].strip(),
                            middle_name=form.cleaned_data["middle_name"].strip(),
                            last_name=form.cleaned_data["last_name"].strip(),
                            suffix=form.cleaned_data["suffix"].strip(),
                            birth_date=form.cleaned_data["birth_date"],
                            sex=form.cleaned_data["sex"],
                            sitio_purok=form.cleaned_data["sitio_purok"].strip(),
                            address=form.cleaned_data["address"].strip(),
                            contact_number=form.cleaned_data["contact_number"].strip(),
                            status="PENDING",
                            created_by=request.user,
                            notes="Walk-in registration; residency verification is required before service approval.",
                        )
                        log(
                            request,
                            "CREATE",
                            selected_resident,
                            "Resident registered through the walk-in service desk; pending residency verification.",
                        )
                        notify_roles(
                            SECRETARY,
                            actor=request.user,
                            title="Walk-in resident needs verification",
                            message=f"{selected_resident} was registered at the service desk and is awaiting residency verification.",
                            target_url=(
                                f"{reverse('residents')}?{urlencode({'q': selected_resident.last_name, 'status': 'PENDING'})}"
                            ),
                            category="action",
                            related_object=selected_resident,
                        )

                    if service == "CERTIFICATE":
                        certificate = CertificateRequest.objects.create(
                            resident=selected_resident,
                            certificate_type=form.cleaned_data["certificate_type"],
                            purpose=form.cleaned_data["purpose"].strip(),
                            request_channel="WALK_IN",
                            status="SUBMITTED",
                            fee_amount=Decimal("0.00"),
                            notes=form.cleaned_data["notes"].strip(),
                            requested_by=request.user,
                        )
                        log(
                            request,
                            "CREATE",
                            certificate,
                            f"Walk-in {certificate.get_certificate_type_display()} request received for {selected_resident}.",
                        )
                        notify_roles(
                            CERT_APPROVE,
                            actor=request.user,
                            title=(
                                "Walk-in certificate request needs resident verification"
                                if selected_resident.status != "ACTIVE"
                                else "Walk-in certificate request needs review and payment"
                            ),
                            message=(
                                f"{certificate.get_certificate_type_display()} for {selected_resident} "
                                + (
                                    "is held until the resident record is verified."
                                    if selected_resident.status != "ACTIVE"
                                    else "is awaiting Treasurer review."
                                )
                            ),
                            target_url=reverse("certificates"),
                            category="action",
                            related_object=certificate,
                        )
                        destination = "certificates"
                    else:
                        linked_account = ResidentAccountApplication.objects.filter(
                            resident=selected_resident,
                            status=ResidentAccountApplication.STATUS_APPROVED,
                            user__is_active=True,
                        ).select_related("user").first()
                        id_application = BarangayIDApplication.objects.create(
                            resident=selected_resident,
                            account_application=linked_account,
                            request_type=form.cleaned_data["request_type"],
                            request_channel="WALK_IN",
                            reason=form.cleaned_data["id_reason"],
                            previous_id=current_id,
                        )
                        log(
                            request,
                            "CREATE",
                            id_application,
                            f"Walk-in {id_application.get_request_type_display().lower()} request received for {selected_resident}.",
                        )
                        notify_roles(
                            BARANGAY_ID_MANAGE,
                            actor=request.user,
                            title=(
                                "Walk-in Barangay ID request needs resident verification"
                                if selected_resident.status != "ACTIVE"
                                else "Walk-in Barangay ID request received"
                            ),
                            message=(
                                f"{id_application.application_number} for {selected_resident} "
                                + (
                                    "is held until the resident record is verified."
                                    if selected_resident.status != "ACTIVE"
                                    else "is awaiting Secretary review."
                                )
                            ),
                            target_url=reverse("barangay_ids") + "?status=SUBMITTED",
                            category="action",
                            related_object=id_application,
                        )
                        if linked_account:
                            notify_user(
                                linked_account.user,
                                actor=request.user,
                                title="Barangay ID request received",
                                message=f"The Barangay received your walk-in ID request {id_application.application_number}.",
                                target_url=reverse("resident_barangay_ids"),
                                category="update",
                                related_object=id_application,
                            )
                        destination = "barangay_ids"
            except IntegrityError:
                form.add_error(
                    None,
                    "A matching request was submitted at the same time. Refresh the page and check the request queue.",
                )
            else:
                resident_needs_verification = selected_resident.status != "ACTIVE"
                if resident_needs_verification:
                    messages.warning(
                        request,
                        "Walk-in request saved. Verify and activate this resident record before the request can be reviewed or issued.",
                    )
                    return redirect(
                        f"{reverse('residents')}?{urlencode({'q': selected_resident.last_name, 'status': selected_resident.status})}"
                    )
                else:
                    messages.success(
                        request,
                        "Walk-in request saved and added to the existing review queue.",
                    )
                return redirect(destination)

    selected_current_id = None
    if selected_resident:
        selected_current_id = BarangayIDApplication.objects.filter(
            resident=selected_resident,
            status="ISSUED",
            is_current=True,
        ).first()

    return render(
        request,
        "core/walkin_service_request_form.html",
        {
            "form": form,
            "selected_resident": selected_resident,
            "selected_resident_has_current_id": bool(selected_current_id),
            "selected_resident_current_id_expired": bool(
                selected_current_id
                and selected_current_id.valid_until
                and selected_current_id.valid_until < timezone.localdate()
            ),
            "resident_search_url": reverse("walkin_resident_search"),
        },
    )


@login_required
@transaction.atomic
def resident_certificate_create(request):

    # Roles permitted to request certificates without resident registration.
    privileged_roles = [
        "Barangay Treasurer",
        "Barangay Secretary",
    ]

    # Check the user's assigned role.

    user_groups = request.user.groups.values_list("name", flat=True)

    is_privileged = any(
        group_name in privileged_roles
        for group_name in user_groups
    )
    # Punong Barangay is not permitted to request certificates.
    if request.user.groups.filter(
        name="Punong Barangay"
    ).exists():
        messages.warning(
            request,
            "The Punong Barangay is not required to request "
            "certificates through the resident portal."
        )
        return redirect("resident_certificate_list")

    # Find approved resident application for ordinary residents.
    application = (
        ResidentAccountApplication.objects
        .select_related("resident")
        .filter(
            user=request.user,
            status=ResidentAccountApplication.STATUS_APPROVED,
            resident__isnull=False,
        )
        .first()
    )

    # Ordinary residents must have approved registration.
    if not is_privileged and not application:
        messages.warning(
            request,
            "You must have an approved resident registration "
            "linked to your account before requesting a certificate.",
        )
        return redirect("resident_certificate_list")

    # Ordinary residents must have an active resident record.
    if not is_privileged and application.resident.status != "ACTIVE":
        messages.error(
            request,
            "Your resident record is not active. "
            "Please contact the Barangay Secretary.",
        )
        return redirect("resident_certificate_list")

    form = ResidentCertificateRequestForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        certificate = form.save(commit=False)

        # Assign resident securely for ordinary residents.
        if not is_privileged:
            certificate.resident = application.resident

        certificate.requested_by = request.user
        certificate.status = "SUBMITTED"
        certificate.request_channel = "STAFF" if is_privileged else "PORTAL"
        certificate.fee_amount = Decimal("0.00")
        certificate.serial_number = None
        certificate.approved_by = None
        certificate.issued_at = None

        certificate.save()

        log(
            request,
            "CREATE",
            certificate,
            "Certificate request submitted through the resident portal.",
        )
        notify_roles(
            CERT_APPROVE,
            actor=request.user,
            title="Certificate request needs review",
            message=f"{certificate.get_certificate_type_display()} for {certificate.resident} is awaiting Treasurer review.",
            target_url=reverse("certificates"),
            category="action",
            related_object=certificate,
        )

        messages.success(
            request,
            "Your certificate request has been submitted successfully.",
        )
        return redirect("resident_certificate_list")

    return render(
        request,
        "core/resident_certificate_form.html",
        {"form": form},
    )


@login_required
def resident_certificate_list(request):
    from .fiscal_year import get_active_fiscal_year

    active_year = get_active_fiscal_year()

    user_groups = list(
        request.user.groups.values_list(
            "name",
            flat=True,
        )
    )

    is_staff_certificate_user = request.user.is_superuser or any(
        group in user_groups
        for group in [
            "System Administrator",
            "Barangay Treasurer",
            "Barangay Secretary",
        ]
    )

    application = None
    certificates = CertificateRequest.objects.none()

    can_request_certificate = False

    can_submit_certificate = False

    # Authorized staff may view their own submitted requests.
    if is_staff_certificate_user:
        certificates = (
            CertificateRequest.objects
            .filter(
                requested_by=request.user,
                created_at__year=active_year,
            )
            .order_by("-created_at")
        )
        can_submit_certificate = "Punong Barangay" not in user_groups

    else:
        # Keep the page available during account setup so it can explain
        # why certificate requests are not yet enabled.
        application = (
            ResidentAccountApplication.objects
            .select_related("resident")
            .filter(user=request.user)
            .first()
        )

        if (
            application
            and application.status == ResidentAccountApplication.STATUS_APPROVED
            and application.resident_id
        ):
            certificates = (
                CertificateRequest.objects
                .filter(
                    resident=application.resident,
                    created_at__year=active_year,
                )
                .order_by("-created_at")
            )

            can_request_certificate = application.resident.status == "ACTIVE"

        can_submit_certificate = (
            can_request_certificate
            and "Punong Barangay" not in user_groups
        )

    return render(
        request,
        "core/resident_certificate_list.html",
        {
            "certificates": certificates,
            "application": application,
            "can_request_certificate": can_request_certificate,
            "can_submit_certificate": can_submit_certificate,
            "is_staff_certificate_user": is_staff_certificate_user,
            "active_fiscal_year": active_year,
        },
    )


def _verified_resident_account(user):
    return (
        ResidentAccountApplication.objects
        .select_related("resident")
        .filter(
            user=user,
            status=ResidentAccountApplication.STATUS_APPROVED,
            resident__status="ACTIVE",
        )
        .first()
    )


def _id_application_account_is_eligible(id_application):
    account_application = id_application.account_application
    if account_application is None:
        return True
    return bool(
        account_application.status == ResidentAccountApplication.STATUS_APPROVED
        and account_application.resident_id == id_application.resident_id
        and account_application.user.is_active
    )


@login_required
def resident_barangay_ids(request):
    application = _verified_resident_account(request.user)
    if not application:
        return render(
            request,
            "core/resident_barangay_ids.html",
            {
                "portal_verified": False,
                "id_applications": [],
                "current_id": None,
                "can_request_id": False,
            },
        )

    current_id = (
        BarangayIDApplication.objects.filter(
            resident=application.resident,
            is_current=True,
            status="ISSUED",
        )
        .select_related("resident", "account_application__user")
        .first()
    )
    pending_exists = BarangayIDApplication.objects.filter(
        resident=application.resident,
        status__in=["SUBMITTED", "IN_REVIEW", "APPROVED"],
    ).exists()
    id_applications = (
        BarangayIDApplication.objects.filter(
            Q(account_application=application)
            | Q(resident=application.resident, is_current=True)
        )
        .select_related("resident", "previous_id")
        .distinct()
        .order_by("-created_at", "-pk")
    )
    return render(
        request,
        "core/resident_barangay_ids.html",
        {
            "portal_verified": True,
            "application": application,
            "id_applications": id_applications,
            "current_id": current_id,
            "has_pending_request": pending_exists,
            "can_request_id": not pending_exists,
        },
    )


@login_required
def resident_barangay_id_request(request):
    application = _verified_resident_account(request.user)
    if not application:
        messages.error(
            request,
            "A Barangay ID request is available after your resident account is approved and linked to an active, verified resident record.",
        )
        return redirect("resident_barangay_ids")

    current_id = (
        BarangayIDApplication.objects.filter(
            resident=application.resident,
            is_current=True,
            status="ISSUED",
        )
        .order_by("-issued_at", "-pk")
        .first()
    )
    pending_exists = BarangayIDApplication.objects.filter(
        resident=application.resident,
        status__in=["SUBMITTED", "IN_REVIEW", "APPROVED"],
    ).exists()
    if pending_exists:
        messages.info(
            request,
            "There is already an open Barangay ID request for this resident. Please wait for it to be processed.",
        )
        return redirect("resident_barangay_ids")

    form = BarangayIDRequestForm(
        request.POST or None,
        current_id=current_id,
    )
    if request.method == "POST" and form.is_valid():
        request_type = form.cleaned_data["request_type"]
        if request_type == "NEW" and current_id:
            form.add_error(
                "request_type",
                "An ID is already issued for this resident. Choose renewal or replacement.",
            )
        elif request_type in {"RENEWAL", "REPLACEMENT"} and not current_id:
            form.add_error(
                "request_type",
                "A current Barangay ID is required for renewal or replacement.",
            )
        else:
            try:
                with transaction.atomic():
                    id_application = BarangayIDApplication.objects.create(
                        resident=application.resident,
                        account_application=application,
                        request_type=request_type,
                        request_channel="PORTAL",
                        reason=form.cleaned_data["reason"],
                        previous_id=current_id,
                    )
            except IntegrityError:
                messages.info(
                    request,
                    "An ID request was submitted moments ago. Please check your ID request page.",
                )
                return redirect("resident_barangay_ids")

            log(
                request,
                "CREATE",
                id_application,
                f"Resident submitted a {id_application.get_request_type_display().lower()} request.",
            )
            notify_roles(
                BARANGAY_ID_MANAGE,
                actor=request.user,
                title="Barangay ID request needs review",
                message=(
                    f"{application.resident} submitted {id_application.application_number} "
                    "for Secretary review."
                ),
                target_url=reverse("barangay_ids") + "?status=SUBMITTED",
                category="action",
                related_object=id_application,
            )
            messages.success(
                request,
                f"Your Barangay ID request was submitted. Reference: {id_application.application_number}.",
            )
            return redirect("resident_barangay_ids")

    return form_page(
        request,
        form,
        "Request a Barangay ID",
        "resident_barangay_ids",
    )


@login_required
def barangay_ids(request):
    if not can(request, *BARANGAY_ID_STAFF):
        return forbidden(request)

    status = request.GET.get("status", "").strip()
    query = request.GET.get("q", "").strip()
    items = BarangayIDApplication.objects.select_related(
        "resident",
        "account_application__user",
        "previous_id",
        "prepared_by",
        "reviewed_by",
        "issued_by",
    )
    allowed_statuses = {value for value, _label in BarangayIDApplication.STATUS_CHOICES}
    if status in allowed_statuses:
        items = items.filter(status=status)
    if query:
        items = items.filter(
            Q(resident__first_name__icontains=query)
            | Q(resident__last_name__icontains=query)
            | Q(application_number__icontains=query)
            | Q(id_number__icontains=query)
        )

    return render(
        request,
        "core/barangay_ids.html",
        {
            "id_applications": items,
            "selected_status": status if status in allowed_statuses else "",
            "search_query": query,
            "status_choices": BarangayIDApplication.STATUS_CHOICES,
            "can_prepare": can(request, *BARANGAY_ID_MANAGE),
            "can_review": can(request, *BARANGAY_ID_REVIEW),
            "can_issue": can(request, *BARANGAY_ID_MANAGE),
            "can_revoke": can(request, *BARANGAY_ID_REVIEW),
        },
    )


@login_required
@require_POST
@transaction.atomic
def barangay_id_start_review(request, pk):
    if not can(request, *BARANGAY_ID_MANAGE):
        return forbidden(request)
    id_application = get_object_or_404(
        BarangayIDApplication.objects.select_for_update().select_related(
            "resident", "account_application__user"
        ),
        pk=pk,
    )
    if id_application.status != "SUBMITTED":
        messages.error(request, "Only submitted ID requests can enter review.")
        return redirect("barangay_ids")
    if id_application.resident.status != "ACTIVE":
        messages.error(
            request,
            "This resident is no longer active. Resolve the resident record before reviewing the ID request.",
        )
        return redirect("barangay_ids")
    if not _id_application_account_is_eligible(id_application):
        messages.error(request, "The resident account is no longer approved and linked to this active resident.")
        return redirect("barangay_ids")

    id_application.status = "IN_REVIEW"
    id_application.prepared_by = request.user
    id_application.prepared_at = timezone.now()
    id_application.save(
        update_fields=["status", "prepared_by", "prepared_at", "updated_at"]
    )
    log(request, "REVIEW", id_application, "Barangay ID request prepared for independent approval.")
    notify_roles(
        BARANGAY_ID_REVIEW,
        actor=request.user,
        title="Barangay ID request needs approval",
        message=(
            f"{id_application.application_number} for {id_application.resident} "
            "is ready for an independent decision."
        ),
        target_url=reverse("barangay_ids") + "?status=IN_REVIEW",
        category="action",
        related_object=id_application,
    )
    messages.success(request, "The request is ready for independent approval.")
    return redirect("barangay_ids")


@login_required
@require_POST
@transaction.atomic
def barangay_id_decide(request, pk):
    if not can(request, *BARANGAY_ID_REVIEW):
        return forbidden(request)
    id_application = get_object_or_404(
        BarangayIDApplication.objects.select_for_update().select_related(
            "resident",
            "account_application__user",
        ),
        pk=pk,
    )
    if id_application.status != "IN_REVIEW":
        messages.error(request, "This ID request is no longer awaiting approval.")
        return redirect("barangay_ids")
    if id_application.prepared_by_id == request.user.pk:
        messages.error(
            request,
            "The staff member who prepared this request cannot approve or reject it.",
        )
        return redirect("barangay_ids")

    decision = request.POST.get("decision", "").strip().upper()
    note = request.POST.get("review_note", "").strip()
    if decision not in {"APPROVE", "REJECT"}:
        messages.error(request, "Choose approve or reject this request.")
        return redirect("barangay_ids")
    if decision == "REJECT" and not note:
        messages.error(request, "Add a reason when rejecting an ID request.")
        return redirect("barangay_ids")
    if id_application.resident.status != "ACTIVE":
        messages.error(request, "Only active, verified residents can receive a Barangay ID.")
        return redirect("barangay_ids")
    if not _id_application_account_is_eligible(id_application):
        messages.error(request, "The resident account is no longer approved and linked to this active resident.")
        return redirect("barangay_ids")

    id_application.status = "APPROVED" if decision == "APPROVE" else "REJECTED"
    id_application.reviewed_by = request.user
    id_application.reviewed_at = timezone.now()
    id_application.review_note = note[:2000]
    id_application.save(
        update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"]
    )
    log(
        request,
        decision,
        id_application,
        note or "Barangay ID request approved for issuance.",
    )
    if id_application.account_application_id:
        notify_user(
            id_application.account_application.user,
            actor=request.user,
            title=(
                "Barangay ID request approved"
                if decision == "APPROVE"
                else "Barangay ID request rejected"
            ),
            message=(
                f"Your request {id_application.application_number} was approved and is awaiting ID issuance."
                if decision == "APPROVE"
                else f"Your request {id_application.application_number} was rejected: {note[:400]}"
            ),
            target_url=reverse("resident_barangay_ids"),
            category="decision",
            related_object=id_application,
        )
    messages.success(
        request,
        "The ID request was approved for issuance." if decision == "APPROVE" else "The ID request was rejected with your reason.",
    )
    return redirect("barangay_ids")


@login_required
@require_POST
@transaction.atomic
def barangay_id_issue(request, pk):
    if not can(request, *BARANGAY_ID_MANAGE):
        return forbidden(request)
    id_application = get_object_or_404(
        BarangayIDApplication.objects.select_for_update().select_related(
            "resident",
            "account_application",
            "previous_id",
            "reviewed_by",
        ),
        pk=pk,
    )
    if id_application.status != "APPROVED":
        messages.error(request, "Only an approved request can be issued.")
        return redirect("barangay_ids")
    if id_application.reviewed_by_id == request.user.pk:
        messages.error(
            request,
            "The approving officer cannot issue the same ID. Ask an authorized Secretary to complete issuance.",
        )
        return redirect("barangay_ids")
    if (
        id_application.resident.status != "ACTIVE"
        or not _id_application_account_is_eligible(id_application)
    ):
        messages.error(request, "The resident account or resident record is no longer eligible for issuance.")
        return redirect("barangay_ids")

    form = BarangayIDIssueForm(request.POST)
    if not form.is_valid():
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
        return redirect("barangay_ids")

    current_id = (
        BarangayIDApplication.objects.select_for_update()
        .filter(resident=id_application.resident, is_current=True, status="ISSUED")
        .first()
    )
    if id_application.previous_id_id:
        if not current_id or current_id.pk != id_application.previous_id_id:
            messages.error(
                request,
                "The resident’s current ID changed after this request. Review the request again before issuing a replacement.",
            )
            return redirect("barangay_ids")
        current_id.status = "SUPERSEDED"
        current_id.is_current = False
        current_id.save(update_fields=["status", "is_current", "updated_at"])
    elif current_id:
        messages.error(
            request,
            "A current ID now exists. Please cancel this new-ID request and ask the resident to request a renewal or replacement.",
        )
        return redirect("barangay_ids")

    issued_at = timezone.now()
    id_application.id_number = f"BID-{issued_at:%Y}-{id_application.pk:06d}"
    id_application.verification_token = uuid.uuid4().hex
    id_application.status = "ISSUED"
    id_application.is_current = True
    id_application.issued_by = request.user
    id_application.issued_at = issued_at
    id_application.valid_until = form.cleaned_data["valid_until"]
    id_application.save(
        update_fields=[
            "id_number",
            "verification_token",
            "status",
            "is_current",
            "issued_by",
            "issued_at",
            "valid_until",
            "updated_at",
        ]
    )
    log(
        request,
        "ISSUED",
        id_application,
        f"Barangay ID {id_application.id_number} issued.",
    )
    if id_application.account_application_id:
        notify_user(
            id_application.account_application.user,
            actor=request.user,
            title="Your Barangay ID is ready",
            message=f"Your Barangay ID {id_application.id_number} has been issued. Sign in to view and print it.",
            target_url=reverse("resident_barangay_ids"),
            category="decision",
            related_object=id_application,
        )
    messages.success(request, f"ID {id_application.id_number} was issued.")
    return redirect("barangay_ids")


@login_required
@require_POST
@transaction.atomic
def barangay_id_revoke(request, pk):
    if not can(request, *BARANGAY_ID_REVIEW):
        return forbidden(request)
    id_application = get_object_or_404(
        BarangayIDApplication.objects.select_for_update().select_related(
            "resident", "account_application__user"
        ),
        pk=pk,
        status="ISSUED",
        is_current=True,
    )
    reason = request.POST.get("reason", "").strip()
    if not reason:
        messages.error(request, "Enter a reason before revoking an issued ID.")
        return redirect("barangay_ids")

    id_application.status = "REVOKED"
    id_application.is_current = False
    id_application.revoked_by = request.user
    id_application.revoked_at = timezone.now()
    id_application.revocation_reason = reason[:500]
    id_application.save(
        update_fields=[
            "status",
            "is_current",
            "revoked_by",
            "revoked_at",
            "revocation_reason",
            "updated_at",
        ]
    )
    log(request, "REVOKED", id_application, reason[:500])
    if id_application.account_application_id:
        notify_user(
            id_application.account_application.user,
            actor=request.user,
            title="Barangay ID status updated",
            message=f"ID {id_application.id_number} was revoked by barangay staff.",
            target_url=reverse("resident_barangay_ids"),
            category="update",
            related_object=id_application,
        )
    messages.success(request, "The ID was revoked and recorded in the audit trail.")
    return redirect("barangay_ids")


@login_required
def barangay_id_print(request, pk):
    today = timezone.localdate()
    id_application = get_object_or_404(
        BarangayIDApplication.objects.select_related(
            "resident", "account_application__resident"
        ),
        pk=pk,
        status="ISSUED",
        id_number__isnull=False,
    )
    if id_application.valid_until and id_application.valid_until < today:
        messages.error(request, "This ID has expired and can no longer be printed as a current ID.")
        if can(request, *BARANGAY_ID_STAFF):
            return redirect("barangay_ids")
        return redirect("resident_barangay_ids")
    staff_access = can(request, *BARANGAY_ID_STAFF)
    resident_application = _verified_resident_account(request.user)
    resident_access = bool(
        resident_application
        and resident_application.resident_id == id_application.resident_id
    )
    if not staff_access and not resident_access:
        return forbidden(request)

    # Give older issued IDs a verification token the first time they are printed.
    if not id_application.verification_token:
        id_application.verification_token = uuid.uuid4().hex
        id_application.save(update_fields=["verification_token", "updated_at"])

    verification_url = request.build_absolute_uri(
        reverse(
            "barangay_id_verify",
            kwargs={"token": id_application.verification_token},
        )
    )
    barangay_settings = BarangaySettings.objects.filter(pk=1).first()
    return render(
        request,
        "core/barangay_id_print.html",
        {
            "id_application": id_application,
            "barangay_settings": barangay_settings,
            "staff_access": staff_access,
            "qr_code_data_uri": _qr_code_data_uri(verification_url),
        },
    )


def _qr_code_data_uri(value):
    qr_widget = reportlab_qr.QrCodeWidget(value)
    x1, y1, x2, y2 = qr_widget.getBounds()
    width = x2 - x1
    height = y2 - y1
    drawing = Drawing(width, height, transform=[1, 0, 0, 1, -x1, -y1])
    drawing.add(qr_widget)
    svg = renderSVG.drawToString(drawing)
    if isinstance(svg, str):
        svg = svg.encode("utf-8")
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode("ascii")


@never_cache
def barangay_id_verify(request, token):
    id_application = (
        BarangayIDApplication.objects.select_related(
            "resident", "account_application__resident"
        )
        .filter(verification_token=token)
        .first()
    )
    today = timezone.localdate()
    if not id_application:
        status_code = "invalid"
        status_label = "Unable to verify this ID"
    elif id_application.status == "REVOKED":
        status_code = "revoked"
        status_label = "Revoked"
    elif id_application.status == "SUPERSEDED":
        status_code = "superseded"
        status_label = "Replaced by a newer ID"
    elif id_application.status != "ISSUED" or not id_application.is_current:
        status_code = "invalid"
        status_label = "Not a current ID"
    elif id_application.valid_until and id_application.valid_until < today:
        status_code = "expired"
        status_label = "Expired"
    else:
        status_code = "valid"
        status_label = "Current and valid"

    return render(
        request,
        "core/barangay_id_verify.html",
        {
            "id_application": id_application,
            "verification_status": status_code,
            "verification_status_label": status_label,
            "barangay_settings": BarangaySettings.objects.filter(pk=1).first(),
        },
    )

@login_required
@require_POST
def certificate_transition(request, pk, action):
    from django.db import transaction

    obj = get_object_or_404(
        CertificateRequest.objects.select_related("resident"),
        pk=pk,
    )

    is_treasurer = request.user.groups.filter(
        name__in=CERT_APPROVE
    ).exists()

    is_certificate_staff = can(request, *CERT)

    if action in ("review", "approve", "reject"):
        if not is_treasurer:
            return forbidden(request)

    elif action in ("issue", "cancel"):
        if not is_certificate_staff:
            return forbidden(request)

    else:
        messages.error(request, "Unknown action.")
        return redirect("certificates")

    if (
        obj.request_channel == "WALK_IN"
        and action in {"review", "approve", "issue"}
        and obj.resident_id
        and obj.resident.status != "ACTIVE"
    ):
        messages.error(
            request,
            "Verify and activate this resident record before processing the walk-in certificate request.",
        )
        return redirect("certificates")

    transitions = {
        "review": (("SUBMITTED",), "REVIEW"),
        "approve": (("REVIEW",), "APPROVED"),
        "reject": (("SUBMITTED", "REVIEW"), "REJECTED"),
        "cancel": (("SUBMITTED", "REVIEW"), "CANCELLED"),
        "issue": (("APPROVED",), "ISSUED"),
    }

    allowed, target = transitions[action]

    if obj.status not in allowed:
        messages.error(
            request,
            "Invalid certificate state transition.",
        )
        return redirect("certificates")

    # TREASURER CONFIRMS PAYMENT AND POSTS COLLECTION
    if action == "approve":

        if request.POST.get("payment_confirmed") != "yes":
            messages.error(
                request,
                "Payment confirmation is required before approval.",
            )
            return redirect("certificates")

        raw_amount = request.POST.get("fee_amount", "").strip()

        try:
            amount = Decimal(raw_amount)

            if not amount.is_finite():
                raise ValueError("Invalid payment amount.")

            if amount < Decimal("0.00"):
                raise ValueError("Payment cannot be negative.")

            if amount > Decimal("99999999.99"):
                raise ValueError("Payment amount is too large.")

            if amount != amount.quantize(Decimal("0.01")):
                raise ValueError(
                    "Payment must have no more than two decimal places."
                )

        except (ArithmeticError, ValueError, TypeError):
            messages.error(
                request,
                "Enter a valid payment amount with up to two decimal "
                "places. Enter 0.00 if the certificate is free.",
            )
            return redirect("certificates")

        if amount > Decimal("0.00"):
            from .fiscal_year import (
                fiscal_year_is_closed,
                get_active_fiscal_year,
            )

            payment_year = timezone.localdate().year
            if payment_year != get_active_fiscal_year():
                messages.error(
                    request,
                    f"Switch the active fiscal year to FY {payment_year} "
                    "before recording this payment.",
                )
                return redirect("certificates")
            if fiscal_year_is_closed(payment_year):
                messages.error(
                    request,
                    f"FY {payment_year} is closed. This payment cannot be "
                    "posted to the treasury register.",
                )
                return redirect("certificates")

        # Save approval and payment atomically.
        with transaction.atomic():

            obj.status = "APPROVED"
            obj.fee_amount = amount
            obj.payment_received_by = request.user
            obj.payment_received_at = timezone.now()
            obj.approved_by = request.user

            # Generate official receipt number.
            if not obj.receipt_number:
                year = obj.payment_received_at.year

                receipt_count = CertificateRequest.objects.filter(
                    receipt_number__startswith=f"BIMS-OR-{year}-"
                ).count()

                obj.receipt_number = (
                    f"BIMS-OR-{year}-{receipt_count + 1:06d}"
                )

            obj.save(
                update_fields=[
                    "status",
                    "fee_amount",
                    "payment_received_by",
                    "payment_received_at",
                    "approved_by",
                    "receipt_number",
                    "updated_at",
                ]
            )

            # Automatically register paid certificate fees
            # in the Treasury Transaction Register.
            if amount > Decimal("0.00"):

                FinancialTransaction.objects.create(
                    transaction_date=timezone.localdate(
                        obj.payment_received_at
                    ),
                    kind="COLLECTION",
                    description=(
                        f"Certificate Fee - "
                        f"{obj.get_certificate_type_display()} - "
                        f"{obj.resident}"
                    )[:250],
                    amount=amount,
                    receipt_reference=obj.receipt_number,
                    status="POSTED",
                    entered_by=request.user,
                )

        log(
            request,
            "APPROVED",
            obj,
            f"Certificate approved. Amount paid: PHP {amount:.2f}",
        )

    elif action == "issue":
        if obj.certificate_type in {"RESIDENCY", "INDIGENCY", "CLEARANCE"} and (
            not obj.resident_id or obj.resident.status != "ACTIVE"
        ):
            messages.error(
                request,
                "Verify and activate the resident record before issuing this certificate.",
            )
            return redirect("certificates")

        indigency_basis = ""
        if obj.certificate_type == "INDIGENCY":
            indigency_basis = request.POST.get("indigency_assessment_basis", "").strip()
            if not indigency_basis:
                messages.error(
                    request,
                    "Record the Barangay's indigency assessment basis before issuing this certificate.",
                )
                return redirect("certificates")

        try:
            with transaction.atomic():
                if indigency_basis:
                    obj.indigency_assessment_basis = indigency_basis[:1500]
                    obj.save(
                        update_fields=["indigency_assessment_basis", "updated_at"]
                    )
                    log(
                        request,
                        "ASSESSMENT_RECORDED",
                        obj,
                        "Internal indigency assessment basis recorded before issuance.",
                    )
                obj.issue(request.user)

        except ValueError as exc:
            messages.error(request, str(exc))
            return redirect("certificates")

    else:

        obj.status = target
        obj.save(update_fields=["status", "updated_at"])

        log(
            request,
            target,
            obj,
            "Certificate workflow transition",
        )

    requester = obj.requested_by if obj.request_channel != "WALK_IN" else None
    if requester is None and obj.resident_id:
        application = ResidentAccountApplication.objects.filter(
            resident_id=obj.resident_id,
            status=ResidentAccountApplication.STATUS_APPROVED,
            user__is_active=True,
        ).select_related("user").first()
        requester = application.user if application else None

    transition_message = {
        "review": "The certificate request is under review.",
        "approve": "The certificate request was approved and payment was recorded.",
        "reject": "The certificate request was rejected. Contact the Barangay office for details.",
        "cancel": "The certificate request was cancelled.",
        "issue": "The certificate has been issued and is ready for collection.",
    }[action]
    if requester:
        notify_user(
            requester,
            actor=request.user,
            title=f"Certificate request {target.lower()}",
            message=transition_message,
            target_url=reverse("resident_certificate_list"),
            category="decision",
            related_object=obj,
        )
    if action == "approve":
        notify_roles(
            CERT,
            actor=request.user,
            title="Approved certificate is ready to issue",
            message=f"{obj.get_certificate_type_display()} for {obj.resident} was approved and needs issuance.",
            target_url=reverse("certificates"),
            category="action",
            related_object=obj,
        )

    messages.success(
        request,
        f"Certificate {target.lower()}.",
    )

    return redirect("certificates")

@login_required
def incidents(request):
    if not can(request, *INCIDENT):
        return forbidden(request)

    from .fiscal_year import get_active_fiscal_year

    active_year = get_active_fiscal_year()

    # Start with incidents from the active fiscal year.
    visible_incidents = Incident.objects.filter(
        incident_date__year=active_year
    )

    # Restrict confidential incidents to authorized users.
    # Users without incident-management permission may only see:
    # - Non-confidential incidents
    # - Incidents they reported
    # - Incidents assigned to them
    if not has_role(request.user, *INCIDENT_MANAGE):
        visible_incidents = visible_incidents.filter(
            Q(confidential=False)
            | Q(reported_by=request.user)
            | Q(assigned_to=request.user)
        )

    # Use the same visibility restrictions for the incident list
    # and all filter options to prevent confidential data leakage.
    visible_incidents = visible_incidents.distinct()

    qs = visible_incidents.select_related(
        "reported_by",
        "assigned_to",
    )

    # FILTER VALUES
    search = request.GET.get("q", "").strip()
    selected_category = request.GET.get("category", "").strip()
    selected_status = request.GET.get("status", "").strip()
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()

    # SEARCH
    if search:
        qs = qs.filter(
            Q(category__icontains=search)
            | Q(description__icontains=search)
            | Q(location__icontains=search)
            | Q(action_taken__icontains=search)
            | Q(reported_by__username__icontains=search)
            | Q(assigned_to__username__icontains=search)
        )

    # CATEGORY FILTER
    # Only categories from incidents the current user may view.
    valid_categories = set(
        visible_incidents.values_list(
            "category",
            flat=True,
        ).distinct()
    )

    if selected_category in valid_categories:
        qs = qs.filter(category=selected_category)
    else:
        selected_category = ""

    # STATUS FILTER
    valid_statuses = {
        value for value, label in Incident.STATUS
    }

    if selected_status in valid_statuses:
        qs = qs.filter(status=selected_status)
    else:
        selected_status = ""

    # DATE RANGE FILTER
    try:
        if date_from:
            datetime.date.fromisoformat(date_from)
            qs = qs.filter(
                incident_date__date__gte=date_from
            )
    except ValueError:
        date_from = ""

    try:
        if date_to:
            datetime.date.fromisoformat(date_to)
            qs = qs.filter(
                incident_date__date__lte=date_to
            )
    except ValueError:
        date_to = ""

    # RESULTS
    result_count = qs.count()

    items = qs.order_by("-incident_date")[:300]

    # PERMISSIONS AND CONTEXT
    can_manage = can(request, *INCIDENT_MANAGE)

    is_tanod = has_role(
        request.user,
        "Barangay Tanod",
    )

    tanod_users = User.objects.filter(
        is_active=True,
        groups__name="Barangay Tanod",
    ).distinct().order_by("username")

    # Do not expose categories from confidential incidents
    # that the current user is not authorized to view.
    category_options = (
        visible_incidents
        .order_by("category")
        .values_list("category", flat=True)
        .distinct()
    )

    return render(
        request,
        "core/incidents.html",
        {
            "items": items,
            "can_manage": can_manage,
            "is_tanod": is_tanod,
            "can_create": can(request, *INCIDENT),
            "current_user_id": request.user.id,
            "tanod_users": tanod_users,

            # Filter context
            "search": search,
            "selected_category": selected_category,
            "selected_status": selected_status,
            "date_from": date_from,
            "date_to": date_to,
            "incident_categories": category_options,
            "incident_statuses": Incident.STATUS,
            "result_count": result_count,

            # Fiscal year context
            "active_fiscal_year": active_year,
        },
    )
@login_required
def incident_create(request):
    if not can(request, *INCIDENT):
        return forbidden(request)

    can_assign = can(request, *INCIDENT_ASSIGN)

    form = IncidentForm(request.POST or None)

    # Only authorized personnel may assign an incident.
    if can_assign:
        form.fields["assigned_to"].queryset = User.objects.filter(
            is_active=True,
            groups__name="Barangay Tanod",
        ).distinct().order_by("username")
    else:
        form.fields.pop("assigned_to", None)

    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)

        obj.reported_by = request.user
        obj.status = "OPEN"
        obj.confidential = True

        # Ignore any manually submitted assignment by unauthorized users.
        if not can_assign:
            obj.assigned_to = None

        obj.save()

        log(request, "CREATE", obj, "Incident logged")
        notify_roles(
            INCIDENT_ASSIGN,
            actor=request.user,
            title="New incident needs triage",
            message="A new incident was logged and needs review or assignment.",
            target_url=reverse("incidents"),
            category="action",
            related_object=obj,
        )
        notify_user(
            obj.assigned_to,
            actor=request.user,
            title="Incident assigned to you",
            message="A new incident was assigned to you.",
            target_url=reverse("incidents"),
            category="action",
            related_object=obj,
        )

        messages.success(request, "Incident saved.")

        return redirect("incidents")

    return form_page(
        request,
        form,
        "Log incident",
        "incidents"
    )

@login_required
@require_POST
def incident_transition(request, pk, action):
    if not can(request, *INCIDENT):
        return forbidden(request)

    incident = get_object_or_404(Incident, pk=pk)

    is_manager = can(request, *INCIDENT_MANAGE)
    is_assigned_tanod = (
        has_role(request.user, "Barangay Tanod")
        and incident.assigned_to_id == request.user.id
    )

    transitions = {
        "start": ("OPEN", "IN_PROGRESS"),
        "resume": ("REFERRED", "IN_PROGRESS"),
        "refer": ("IN_PROGRESS", "REFERRED"),
        "close": (("IN_PROGRESS", "REFERRED"), "CLOSED"),
        "reopen": ("CLOSED", "IN_PROGRESS"),
    }

    if action not in transitions:
        messages.error(request, "Invalid incident action.")
        return redirect("incidents")

    allowed_from, new_status = transitions[action]

    if isinstance(allowed_from, str):
        allowed_from = (allowed_from,)

    if incident.status not in allowed_from:
        messages.error(
            request,
            "This incident cannot perform the requested transition."
        )
        return redirect("incidents")

    # Tanod may only start or resume an incident assigned to them.
    if action in ("start", "resume"):
        if not (is_manager or is_assigned_tanod):
            return forbidden(request)

    # Referral, closure, and reopening are management-only.
    elif not is_manager:
        return forbidden(request)

    old_status = incident.status
    incident.status = new_status

    incident.save(update_fields=["status", "updated_at"])

    log(
        request,
        action.upper(),
        incident,
        f"Incident status changed from {old_status} to {new_status}."
    )
    notify_users(
        [incident.reported_by, incident.assigned_to],
        actor=request.user,
        title=f"Incident {new_status.replace('_', ' ').lower()}",
        message=f"The incident status changed from {old_status.replace('_', ' ').lower()} to {new_status.replace('_', ' ').lower()}.",
        target_url=reverse("incidents"),
        category="decision",
        related_object=incident,
    )

    messages.success(
        request,
        f"Incident status updated to {incident.get_status_display()}."
    )

    return redirect("incidents")

@login_required
@require_POST
def incident_update_progress(request, pk):
    if not can(request, *INCIDENT):
        return forbidden(request)

    incident = get_object_or_404(Incident, pk=pk)

    is_manager = can(request, *INCIDENT_MANAGE)

    is_assigned_tanod = (
        has_role(request.user, "Barangay Tanod")
        and incident.assigned_to_id == request.user.id
    )

    # Only management or the assigned Tanod may update progress.
    if not (is_manager or is_assigned_tanod):
        return forbidden(request)

    if incident.status not in ("IN_PROGRESS", "REFERRED"):
        messages.error(
            request,
            "Progress can only be updated for incidents being handled."
        )
        return redirect("incidents")

    action_taken = request.POST.get("action_taken", "").strip()

    if not action_taken:
        messages.error(request, "Please enter the handling progress.")
        return redirect("incidents")

    old_action_taken = incident.action_taken

    incident.action_taken = action_taken

    incident.save(update_fields=["action_taken", "updated_at"])

    log(
        request,
        "UPDATE_PROGRESS",
        incident,
        f"Incident handling progress updated. Previous entry: "
        f"{old_action_taken[:500]}. New entry: {action_taken[:500]}"
    )

    messages.success(request, "Incident progress updated successfully.")

    return redirect("incidents")

@login_required
@require_POST
def incident_assign(request, pk):
    if not can(request, *INCIDENT_ASSIGN):
        return forbidden(request)

    incident = get_object_or_404(Incident, pk=pk)

    # Only active Barangay Tanod accounts may receive assignments.
    tanod_id = request.POST.get("assigned_to", "").strip()

    if not tanod_id:
        messages.error(request, "Please select a Barangay Tanod.")
        return redirect("incidents")

    tanod = get_object_or_404(
        User,
        pk=tanod_id,
        is_active=True,
        groups__name="Barangay Tanod",
    )

    previous_assignee = incident.assigned_to

    incident.assigned_to = tanod
    incident.save(update_fields=["assigned_to", "updated_at"])

    log(
        request,
        "ASSIGN",
        incident,
        (
            f"Incident assigned/reassigned from "
            f"{previous_assignee or 'Unassigned'} to {tanod.username}."
        ),
    )

    messages.success(
        request,
        f"Incident assigned to {tanod.get_full_name() or tanod.username}."
    )

    return redirect("incidents")

def build_year_end_readiness(fiscal_year, ignore_closing_id=None):
    from .fiscal_year import (
        INITIAL_BASELINE_YEAR,
        get_fiscal_year_activation_error,
    )

    year_complete = fiscal_year < timezone.localdate().year
    activation_error = get_fiscal_year_activation_error(fiscal_year)
    opening_exists = TreasuryOpeningBalance.objects.filter(
        fiscal_year=fiscal_year
    ).exists()
    is_initial_baseline = (
        fiscal_year == INITIAL_BASELINE_YEAR
        and not opening_exists
        and not TreasuryYearEndClosing.objects.filter(
            fiscal_year__lt=fiscal_year
        ).exists()
    )
    opening_ready = activation_error is None or is_initial_baseline

    draft_financial_count = FinancialTransaction.objects.filter(
        transaction_date__year=fiscal_year,
        status="DRAFT",
    ).count()
    pending_cash_count = CashManagement.objects.filter(
        transaction_date__year=fiscal_year,
        status="PENDING",
    ).count()

    closing_query = TreasuryYearEndClosing.objects.filter(
        fiscal_year=fiscal_year
    )
    if ignore_closing_id:
        closing_query = closing_query.exclude(pk=ignore_closing_id)
    has_closing = closing_query.exists()
    existing_closing = TreasuryYearEndClosing.objects.filter(
        fiscal_year=fiscal_year
    ).first()

    rows = [
        {
            "label": "Fiscal year is complete",
            "ready": year_complete,
            "detail": (
                f"FY {fiscal_year} is complete."
                if year_complete
                else f"Prepare the closing after December 31, {fiscal_year}."
            ),
        },
        {
            "label": "Official opening balance is valid",
            "ready": opening_ready,
            "detail": (
                "The opening balance is ready for reconciliation."
                if opening_ready and not is_initial_baseline
                else (
                    "The initial baseline opening balance will be created "
                    "during preparation."
                    if is_initial_baseline
                    else activation_error
                )
            ),
        },
        {
            "label": "Draft financial transactions are resolved",
            "ready": draft_financial_count == 0,
            "detail": (
                "No draft financial transactions remain."
                if draft_financial_count == 0
                else f"{draft_financial_count} draft transaction(s) need review."
            ),
        },
        {
            "label": "Cash entries are verified or resolved",
            "ready": pending_cash_count == 0,
            "detail": (
                "No cash entries are awaiting verification."
                if pending_cash_count == 0
                else f"{pending_cash_count} cash entry/entries await verification."
            ),
        },
        {
            "label": "No closing record already exists",
            "ready": not has_closing,
            "detail": (
                "No closing has been prepared for this year."
                if not has_closing
                else (
                    "A draft closing is awaiting independent approval."
                    if existing_closing and existing_closing.status == "DRAFT"
                    else "This fiscal year already has an approved closing."
                )
            ),
        },
    ]
    core_ready = all(row["ready"] for row in rows[:4])
    return {
        "rows": rows,
        "can_prepare": core_ready and not has_closing,
        "can_approve": core_ready,
        "blockers": [row["detail"] for row in rows if not row["ready"]],
        "draft_financial_count": draft_financial_count,
        "pending_cash_count": pending_cash_count,
    }


def year_end_reopen_blocker(fiscal_year):
    later_opening = TreasuryOpeningBalance.objects.filter(
        fiscal_year__gt=fiscal_year
    ).exists()
    later_closing = TreasuryYearEndClosing.objects.filter(
        fiscal_year__gt=fiscal_year
    ).exists()
    later_financial = FinancialTransaction.objects.filter(
        transaction_date__year__gt=fiscal_year
    ).exists()
    later_cash = CashManagement.objects.filter(
        transaction_date__year__gt=fiscal_year
    ).exists()
    later_certificate_payment = CertificateRequest.objects.filter(
        payment_received_at__year__gt=fiscal_year
    ).exists()

    if any((later_opening, later_closing, later_financial, later_cash, later_certificate_payment)):
        return (
            f"FY {fiscal_year} cannot be reopened while later-year treasury "
            "records or opening balances exist. Reconcile later years first."
        )
    return None


@login_required
def finance(request):
    if not can(request, *FINANCE_VIEW):
        return forbidden(request)

    from .fiscal_year import get_active_fiscal_year, fiscal_year_is_closed

    active_year = get_active_fiscal_year()
    active_fiscal_year_closed = fiscal_year_is_closed(active_year)

    # =========================================================
    # 1. FINANCIAL TRANSACTION TOTALS
    # =========================================================
    transaction_totals = (
        FinancialTransaction.objects.filter(
            transaction_date__year=active_year,
            status__in=["POSTED", "RECONCILED"],
        )
        .values("kind")
        .annotate(total=Sum("amount"))
    )
    totals = list(transaction_totals)

    # =========================================================
    # 2. GET BEGINNING CASH ON HAND
    # =========================================================
    opening_balance_record = (
        TreasuryOpeningBalance.objects.filter(
            fiscal_year=active_year
        ).first()
    )

    previous_closing = (
        TreasuryYearEndClosing.objects.filter(
            fiscal_year=active_year - 1,
            status="APPROVED",
        ).first()
    )

    opening_balance_warning = False

    if opening_balance_record:
        beginning_cash_on_hand = (
            opening_balance_record.beginning_cash_on_hand
        )
        opening_balance_source = "Official Opening Balance"

        if (
            previous_closing
            and opening_balance_record.carried_forward_from
            == active_year - 1
            and beginning_cash_on_hand
            != previous_closing.ending_cash_on_hand
        ):
            opening_balance_warning = True

    elif previous_closing:
        beginning_cash_on_hand = (
            previous_closing.ending_cash_on_hand
        )
        opening_balance_source = (
            f"Carried forward from FY {active_year - 1}"
        )

    else:
        beginning_cash_on_hand = Decimal("0.00")
        opening_balance_source = "No official opening balance found"
        opening_balance_warning = True

    # =========================================================
    # 3. CENTRALIZED TREASURY CALCULATION
    # =========================================================
    treasury_totals = calculate_year_end_closing(
        fiscal_year=active_year,
        beginning_cash_on_hand=beginning_cash_on_hand,
    )

    financial_collections = treasury_totals[
        "financial_collections"
    ]
    certificate_collections = treasury_totals[
        "certificate_collections"
    ]
    collection_total = treasury_totals["total_collections"]

    total_disbursements = treasury_totals["cash_disbursements"]
    verified_deposits = treasury_totals["verified_deposits"]
    verified_deductions = treasury_totals["verified_deductions"]

    adjustment_increases = treasury_totals["adjustment_increases"]
    adjustment_decreases = treasury_totals["adjustment_decreases"]

    cash_on_hand = treasury_totals["ending_cash_on_hand"]

    # =========================================================
    # 4. UPDATE COLLECTION TOTAL IN SUMMARY
    # =========================================================
    collection_found = False

    for item in totals:
        if item["kind"] == "COLLECTION":
            item["total"] = collection_total
            collection_found = True
            break

    if not collection_found:
        totals.append({
            "kind": "COLLECTION",
            "total": collection_total,
        })

    # =========================================================
    # 5. FINANCIAL TRANSACTION REGISTER
    # =========================================================
    financial_items = list(
        FinancialTransaction.objects.filter(
            transaction_date__year=active_year,
        ).select_related(
            "entered_by",
            "approved_by",
        )
    )

    for item in financial_items:
        item.register_source = "FINANCIAL"
        item.register_type = item.get_kind_display()
        item.register_amount = item.amount
        item.register_description = item.description
        item.register_reference = item.reference_number or "-"
        item.register_status = item.get_status_display()
        item.register_date = item.transaction_date
        item.register_entered_by = item.entered_by
        item.register_approved_by = item.approved_by

    # =========================================================
    # 6. CASH MANAGEMENT TRANSACTION REGISTER
    # =========================================================
    cash_items = list(
        CashManagement.objects.filter(
            transaction_date__year=active_year,
        ).select_related(
            "entered_by",
            "verified_by",
        )
    )

    for item in cash_items:
        item.register_source = "CASH_MANAGEMENT"

        if item.transaction_type == "BANK_DEPOSIT":
            item.register_type = "Bank Deposit"
        elif item.transaction_type == "CASH_DEDUCTION":
            item.register_type = "Cash Deduction"
        else:
            item.register_type = item.get_transaction_type_display()

        item.register_amount = item.amount
        item.register_description = item.description
        item.register_reference = item.reference_number or "-"
        item.register_status = item.get_status_display()
        item.register_date = item.transaction_date
        item.register_entered_by = item.entered_by
        item.register_approved_by = item.verified_by

    # =========================================================
    # 7. COMBINED TRANSACTION REGISTER
    # =========================================================
    combined_items = financial_items + cash_items

    combined_items.sort(
        key=lambda item: item.register_date,
        reverse=True,
    )

    items = combined_items[:300]

    # =========================================================
    # 8. PENDING FINANCIAL TRANSACTIONS
    # =========================================================
    pending_financial_items = (
        FinancialTransaction.objects.filter(
            status="DRAFT",
            transaction_date__year=active_year,
            kind__in=["COLLECTION", "DISBURSEMENT", "ADJUSTMENT"],
        )
        .select_related("entered_by")
        .order_by("-created_at")
    )

    # =========================================================
    # 9. PENDING CASH MANAGEMENT TRANSACTIONS
    # =========================================================
    pending_cash_items = (
        CashManagement.objects.filter(
            status="PENDING",
            transaction_date__year=active_year,
        )
        .select_related("entered_by")
        .order_by("-created_at")
    )

    # Compatibility alias used by the existing Finance template/context.
    pending_items = pending_cash_items

    # =========================================================
    # 14. EXISTING CASH MANAGEMENT HISTORY FILTERS
    # =========================================================
    date_from = request.GET.get("date_from", "")
    date_to = request.GET.get("date_to", "")
    selected_type = request.GET.get("transaction_type", "")
    selected_status = request.GET.get("status", "")

    entries = (
        CashManagement.objects.filter(
            transaction_date__year=active_year,
        ).select_related(
            "entered_by",
            "verified_by",
        )
        .order_by("-transaction_date", "-created_at")
    )

    if date_from:
        entries = entries.filter(transaction_date__gte=date_from)

    if date_to:
        entries = entries.filter(transaction_date__lte=date_to)

    if selected_type in ["BANK_DEPOSIT", "CASH_DEDUCTION"]:
        entries = entries.filter(
            transaction_type=selected_type
        )

    if selected_status in [
        "PENDING", "VERIFIED", "REJECTED", "CANCELLED"
    ]:
        entries = entries.filter(status=selected_status)

    # =========================================================
    # 15. EXISTING CASH MANAGEMENT HISTORY TOTALS
    # =========================================================
    history_total_deposits = Decimal("0.00")
    history_total_deductions = Decimal("0.00")

    for entry in entries:
        if entry.transaction_type == "BANK_DEPOSIT":
            history_total_deposits += entry.amount

        elif entry.transaction_type == "CASH_DEDUCTION":
            history_total_deductions += entry.amount

    total_transactions = entries.count()

    # =========================================================
    # 16. TREASURY HISTORY - NEW UNIFIED FILTERS
    # =========================================================

    history_view = request.GET.get("history_view", "ALL")
    history_status = request.GET.get("history_status", "")
    history_search = request.GET.get("history_search", "").strip()
    history_year = str(active_year)

    # =========================================================
    # 16A. TREASURY HISTORY - YEAR FILTER
    # =========================================================

    history_year = request.GET.get(
        "history_year",
        ""
    ).strip()

    # Collect years that actually have treasury records.
    financial_years = set(
        FinancialTransaction.objects.dates(
            "transaction_date", "year"
        ).values_list(
            "transaction_date__year",
            flat=True
        )
    )

    cash_management_years = set(
        CashManagement.objects.dates(
            "transaction_date", "year"
        ).values_list(
            "transaction_date__year",
            flat=True
        )
    )

    certificate_years = set(
        CertificateRequest.objects.filter(
            payment_received_at__isnull=False
        ).dates(
            "payment_received_at", "year"
        ).values_list(
            "payment_received_at__year",
            flat=True
        )
    )

    history_years = sorted(
        financial_years
        | cash_management_years
        | certificate_years
        | {active_year},
        reverse=True,
    )

    # Default to ALL YEARS.
    # Only apply a year filter when the user explicitly selects one.
    if history_year:
        try:
            selected_year = int(history_year)

            if selected_year not in history_years:
                history_year = ""

        except (ValueError, TypeError):
            history_year = ""


 # =========================================================
    # 16B. VALID HISTORY FILTERS
    # =========================================================

    valid_history_views = [
        "ALL",
        "COLLECTION",
        "DISBURSEMENT",
        "BANK_DEPOSIT",
        "CASH_DEDUCTION",
        "ADJUSTMENT",
    ]

    if history_view not in valid_history_views:
        history_view = "ALL"

    valid_history_statuses = [
        "DRAFT",
        "POSTED",
        "RECONCILED",
        "VOID",
        "PENDING",
        "VERIFIED",
        "REJECTED",
        "CANCELLED",
        "APPROVED",
        "ISSUED",
    ]

    if history_status not in valid_history_statuses:
        history_status = ""

    history_items = []
    # =========================================================
    # 17. FINANCIAL TRANSACTIONS FOR HISTORY
    # =========================================================

    financial_history = (
        FinancialTransaction.objects.select_related(
            "entered_by",
            "approved_by",
        )
        .exclude(
            description__startswith="Certificate Fee"
        )
    )

    if history_year:
        financial_history = financial_history.filter(
            transaction_date__year=history_year
        )
    if date_from:
        financial_history = financial_history.filter(
            transaction_date__gte=date_from
        )

    if date_to:
        financial_history = financial_history.filter(
            transaction_date__lte=date_to
        )

    if history_view in [
        "COLLECTION",
        "DISBURSEMENT",
        "ADJUSTMENT",
    ]:
        financial_history = financial_history.filter(
            kind=history_view
        )

    if history_status in [
        "DRAFT", "POSTED", "RECONCILED", "VOID"
    ]:
        financial_history = financial_history.filter(
            status=history_status
        )

    if history_search:
        financial_history = financial_history.filter(
            Q(description__icontains=history_search)
            | Q(receipt_reference__icontains=history_search)
            | Q(kind__icontains=history_search)
            | Q(status__icontains=history_search)
            | Q(entered_by__username__icontains=history_search)
            | Q(entered_by__first_name__icontains=history_search)
            | Q(entered_by__last_name__icontains=history_search)
            | Q(approved_by__username__icontains=history_search)
        )

    for item in financial_history:
        item.register_source = "FINANCIAL"
        item.register_type = item.get_kind_display()
        item.register_amount = item.amount
        item.register_description = item.description
        item.register_reference = item.reference_number or "-"
        item.register_status = item.get_status_display()
        item.register_date = item.transaction_date
        item.register_entered_by = item.entered_by
        item.register_approved_by = item.approved_by

        history_items.append(item)

    # =========================================================
    # 18. CERTIFICATE FEES - COLLECTION HISTORY
    # =========================================================
    certificate_history = (
        CertificateRequest.objects.select_related("resident")
        .filter(
            payment_received_at__isnull=False,
            fee_amount__gt=0,
            status__in=["APPROVED", "ISSUED"],
        )
    )
    if history_year:
        certificate_history = certificate_history.filter(
            payment_received_at__year=history_year
        )
    if date_from:
        certificate_history = certificate_history.filter(
            payment_received_at__date__gte=date_from
        )

    if date_to:
        certificate_history = certificate_history.filter(
            payment_received_at__date__lte=date_to
        )

    if history_view in ["COLLECTION", "ALL"]:
        if history_status in ["APPROVED", "ISSUED"]:
            certificate_history = certificate_history.filter(
                status=history_status
            )

        if history_search:
            certificate_history = certificate_history.filter(
                Q(serial_number__icontains=history_search)
                | Q(certificate_type__icontains=history_search)
                | Q(purpose__icontains=history_search)
                | Q(resident__first_name__icontains=history_search)
                | Q(resident__last_name__icontains=history_search)
                | Q(resident__middle_name__icontains=history_search)
            )

        for certificate in certificate_history:
            resident_name = str(certificate.resident)

            certificate_date = (
                certificate.payment_received_at.date()
                if hasattr(certificate.payment_received_at, "date")
                else certificate.payment_received_at
            )

            history_items.append(
                SimpleNamespace(
                    register_source="CERTIFICATE",
                    register_type="Certificate Fee",
                    register_description=(
                        f"{certificate.get_certificate_type_display()} "
                        f"— {resident_name}"
                    ),
                    register_reference=(
                        certificate.serial_number or "-"
                    ),
                    register_amount=certificate.fee_amount,
                    register_status=certificate.get_status_display(),
                    register_date=certificate_date,
                    register_entered_by=None,
                    register_approved_by=None,
                    register_resident=resident_name,
                )
            )

    # =========================================================
    # 19. CASH MANAGEMENT RECORDS FOR TREASURY HISTORY
    # =========================================================
    cash_history = (
        CashManagement.objects.select_related(
            "entered_by",
            "verified_by",
        )
        .all()
    )
    if history_year:
        cash_history = cash_history.filter(
            transaction_date__year=history_year
        )
    if date_from:
        cash_history = cash_history.filter(
            transaction_date__gte=date_from
        )

    if date_to:
        cash_history = cash_history.filter(
            transaction_date__lte=date_to
        )

    if history_view == "BANK_DEPOSIT":
        cash_history = cash_history.filter(
            transaction_type="BANK_DEPOSIT"
        )

    elif history_view == "CASH_DEDUCTION":
        cash_history = cash_history.filter(
            transaction_type="CASH_DEDUCTION"
        )

    elif history_view not in ["ALL"]:
        cash_history = cash_history.none()

    if history_status in [
        "PENDING", "VERIFIED", "REJECTED", "CANCELLED"
    ]:
        cash_history = cash_history.filter(
            status=history_status
        )

    if history_search:
        cash_history = cash_history.filter(
            Q(description__icontains=history_search)
            | Q(reference_number__icontains=history_search)
            | Q(transaction_type__icontains=history_search)
            | Q(status__icontains=history_search)
            | Q(entered_by__username__icontains=history_search)
            | Q(entered_by__first_name__icontains=history_search)
            | Q(entered_by__last_name__icontains=history_search)
            | Q(verified_by__username__icontains=history_search)
        )

    for item in cash_history:
        item.register_source = "CASH_MANAGEMENT"

        if item.transaction_type == "BANK_DEPOSIT":
            item.register_type = "Bank Deposit"
        else:
            item.register_type = "Cash Deduction"

        item.register_amount = item.amount
        item.register_description = item.description
        item.register_reference = item.reference_number or "-"
        item.register_status = item.get_status_display()
        item.register_date = item.transaction_date
        item.register_entered_by = item.entered_by
        item.register_approved_by = item.verified_by

        history_items.append(item)

    # =========================================================
    # 20. FILTERED TREASURY HISTORY TOTALS
    # =========================================================
    history_items.sort(
        key=lambda item: item.register_date,
        reverse=True,
    )

    history_collections_total = sum(
        (
            item.register_amount
            for item in history_items
            if item.register_source == "FINANCIAL"
            and getattr(item, "kind", "") == "COLLECTION"
            and item.register_status in ["Posted", "Reconciled"]
        ),
        Decimal("0.00"),
    )

    history_certificate_total = sum(
        (
            item.register_amount
            for item in history_items
            if item.register_source == "CERTIFICATE"
        ),
        Decimal("0.00"),
    )

    history_disbursements_total = sum(
        (
            item.register_amount
            for item in history_items
            if item.register_source == "FINANCIAL"
            and getattr(item, "kind", "") == "DISBURSEMENT"
            and item.register_status in ["Posted", "Reconciled"]
        ),
        Decimal("0.00"),
    )

    history_deposits_total = sum(
        (
            item.register_amount
            for item in history_items
            if item.register_source == "CASH_MANAGEMENT"
            and getattr(item, "transaction_type", "") == "BANK_DEPOSIT"
            and item.register_status == "Verified"
        ),
        Decimal("0.00"),
    )

    history_deductions_total = sum(
        (
            item.register_amount
            for item in history_items
            if item.register_source == "CASH_MANAGEMENT"
            and getattr(item, "transaction_type", "") == "CASH_DEDUCTION"
            and item.register_status == "Verified"
        ),
        Decimal("0.00"),
    )

    # =========================================================
    # 21. TREASURY PERMISSIONS
    # =========================================================
    can_enter = (
        request.user.is_superuser
        or request.user.groups.filter(
            name="Barangay Treasurer"
        ).exists()
        or request.user.groups.filter(name__in=ADMIN).exists()
    )

    can_approve = can(request, *FINANCE_APPROVE)
    # =========================================================
    # 21A. TREASURY YEAR-END CLOSING RECORDS
    # =========================================================
    year_end_closings = (
        TreasuryYearEndClosing.objects.select_related(
            "prepared_by",
            "approved_by",
        )
        .prefetch_related("reopen_requests")
        .order_by("-fiscal_year")
    )
    for closing in year_end_closings:
        closing.reopen_history = list(closing.reopen_requests.all())
        closing.was_reopened = any(
            item.status == "APPROVED"
            for item in closing.reopen_history
        )
        closing.has_pending_reopen_request = any(
            item.status == "PENDING"
            for item in closing.reopen_history
        )
        closing.reopen_blocker = year_end_reopen_blocker(
            closing.fiscal_year
        )
        closing.can_request_reopen = (
            closing.status == "APPROVED"
            and not closing.reopen_blocker
            and not closing.has_pending_reopen_request
        )
        closing.can_refresh = (
            closing.status == "DRAFT"
            and build_year_end_readiness(
                closing.fiscal_year,
                ignore_closing_id=closing.pk,
            )["can_approve"]
        )
    year_end_reopen_requests = (
        TreasuryYearEndReopenRequest.objects.select_related(
            "closing",
            "requested_by",
            "reviewed_by",
        )
        .order_by("-created_at", "-pk")
    )
    year_end_readiness = build_year_end_readiness(active_year)
    # =========================================================
    # 22. PAGE CONTEXT
    # =========================================================
    context = {
        # Overview
        "active_fiscal_year": active_year,
        "active_fiscal_year_closed": active_fiscal_year_closed,
        "items": items,
        "totals": totals,
        "collection_total": collection_total,
        "verified_deposits": verified_deposits,
        "verified_deductions": verified_deductions,
        "total_disbursements": total_disbursements,
        "adjustment_increases": adjustment_increases,
        "adjustment_decreases": adjustment_decreases,
        "year_end_closings": year_end_closings,
        "year_end_reopen_requests": year_end_reopen_requests,
        "year_end_readiness": year_end_readiness["rows"],
        "can_prepare_year_end": year_end_readiness["can_prepare"],
        "cash_on_hand": cash_on_hand,
        "beginning_cash_on_hand": beginning_cash_on_hand,
        "opening_balance_source": opening_balance_source,
        "opening_balance_warning": opening_balance_warning,
        "financial_collections": financial_collections,
        "certificate_collections": certificate_collections,
        # Dynamic Official Barangay Header
        "barangay_settings": BarangaySettings.objects.filter(pk=1).first(),
        # Cash Management
        "pending_financial_items": pending_financial_items,
        "pending_cash_items": pending_items,
        "pending_items": pending_items,
        "can_enter": can_enter,
        "can_approve": can_approve,

        # Existing Cash Management History (preserved)
        "entries": entries,
        "date_from": date_from,
        "date_to": date_to,
        "selected_type": selected_type,
        "selected_status": selected_status,
        "total_deposits": history_total_deposits,
        "total_deductions": history_total_deductions,
        "total_transactions": total_transactions,

        # New Unified Treasury History
        "history_items": history_items,
        "history_view": history_view,
        "history_status": history_status,
        "history_search": history_search,
        "history_collections_total": (
            history_collections_total
            + history_certificate_total
        ),
        "history_certificate_total": history_certificate_total,
        "history_disbursements_total": (
            history_disbursements_total
        ),
        "history_deposits_total": history_deposits_total,
        "history_deductions_total": history_deductions_total,
        "history_total_records": len(history_items),
        "history_year": history_year,
        "history_years": history_years,

    }

    return render(request, "core/finance.html", context)


@login_required
@require_POST
def treasury_year_end_closing_approve(request, pk):
    # Only authorized finance approvers may approve.
    if not can(request, *FINANCE_APPROVE):
        return forbidden(request)

    closing = get_object_or_404(
        TreasuryYearEndClosing,
        pk=pk,
    )

    # Only draft closings may be approved.
    if closing.status != "DRAFT":
        messages.error(
            request,
            "Only draft Year-End Closings can be approved.",
        )
        return redirect("finance")

    # The preparer cannot approve their own closing.
    if closing.prepared_by_id == request.user.id:
        messages.error(
            request,
            (
                "You cannot approve your own Year-End Closing. "
                "An independent authorized approver is required."
            ),
        )
        return redirect("finance")

    readiness = build_year_end_readiness(
        closing.fiscal_year,
        ignore_closing_id=closing.pk,
    )
    if not readiness["can_approve"]:
        blocker = next(
            (row["detail"] for row in readiness["rows"] if not row["ready"]),
            "Resolve year-end readiness items before approval.",
        )
        messages.error(
            request,
            f"FY {closing.fiscal_year} cannot be approved yet: {blocker}",
        )
        return redirect("finance")

    opening_record = TreasuryOpeningBalance.objects.filter(
        fiscal_year=closing.fiscal_year
    ).first()
    if opening_record is None:
        messages.error(
            request,
            "The official opening balance is missing. Approval was blocked.",
        )
        return redirect("finance")

    latest_calculation = calculate_year_end_closing(
        closing.fiscal_year,
        opening_record.beginning_cash_on_hand,
    )
    if (
        closing.beginning_cash_on_hand
        != latest_calculation["beginning_cash_on_hand"]
        or closing.ending_cash_on_hand
        != latest_calculation["ending_cash_on_hand"]
    ):
        messages.error(
            request,
            "Treasury activity changed after this draft was prepared. "
            "Refresh the draft and review the updated totals before approval.",
        )
        return redirect("finance")

    # Record independent approval.
    closing.status = "APPROVED"
    closing.approved_by = request.user
    closing.approved_at = timezone.now()

    closing.save(
        update_fields=[
            "status",
            "approved_by",
            "approved_at",
            "updated_at",
        ]
    )

    log(
        request,
        "APPROVE",
        closing,
        (
            f"Treasury Year-End Closing FY "
            f"{closing.fiscal_year} approved. "
            f"Ending Cash on Hand: "
            f"{closing.ending_cash_on_hand}."
        ),
    )

    notify_user(
        closing.prepared_by,
        actor=request.user,
        title=f"FY {closing.fiscal_year} closing approved",
        message=(
            "Your year-end closing was approved. Ending cash on hand: "
            f"₱{closing.ending_cash_on_hand}."
        ),
        target_url=f"{reverse('finance')}#closing",
        category="decision",
        related_object=closing,
    )

    messages.success(
        request,
        (
            f"Year-End Closing for FY {closing.fiscal_year} "
            "has been approved successfully."
        ),
    )

    return redirect("finance")


@login_required
@require_POST
def treasury_year_end_closing_reopen_request(request, pk):
    if not can(request, *FINANCE_ENTRY):
        return forbidden(request)

    closing = get_object_or_404(TreasuryYearEndClosing, pk=pk)
    if closing.status != "APPROVED":
        messages.error(request, "Only approved closings can be reopened.")
        return redirect("/finance/#closing")

    blocker = year_end_reopen_blocker(closing.fiscal_year)
    if blocker:
        messages.error(request, blocker)
        return redirect("/finance/#closing")

    reason = request.POST.get("reason", "").strip()
    if len(reason) < 10:
        messages.error(
            request,
            "Enter a reopen reason with at least 10 characters.",
        )
        return redirect("/finance/#closing")

    if closing.reopen_requests.filter(status="PENDING").exists():
        messages.error(
            request,
            "A reopen request is already waiting for independent review.",
        )
        return redirect("/finance/#closing")

    latest_revision = closing.reopen_requests.order_by(
        "-revision_number"
    ).values_list("revision_number", flat=True).first() or 0

    try:
        with transaction.atomic():
            reopen_request = TreasuryYearEndReopenRequest.objects.create(
                closing=closing,
                revision_number=latest_revision + 1,
                reason=reason,
                requested_by=request.user,
            )
            log(
                request,
                "REOPEN_REQUEST",
                closing,
                (
                    f"Requested reopening approved FY {closing.fiscal_year} "
                    f"as revision {reopen_request.revision_number}. "
                    f"Reason: {reason}"
                ),
            )
            notify_roles(
                FINANCE_APPROVE,
                actor=request.user,
                title=f"FY {closing.fiscal_year} reopen request needs approval",
                message=(
                    f"Revision {reopen_request.revision_number} was requested. "
                    f"Reason: {reason}"
                ),
                target_url=f"{reverse('finance')}#closing",
                category="action",
                related_object=reopen_request,
            )
    except IntegrityError:
        messages.error(
            request,
            "A reopen request is already waiting for independent review.",
        )
        return redirect("/finance/#closing")

    messages.success(
        request,
        f"Reopen request for FY {closing.fiscal_year} was sent for "
        "independent approval.",
    )
    return redirect("/finance/#closing")


@login_required
@require_POST
def treasury_year_end_reopen_decision(request, pk, action):
    if not can(request, *FINANCE_APPROVE):
        return forbidden(request)

    reopen_request = get_object_or_404(
        TreasuryYearEndReopenRequest.objects.select_related(
            "closing",
            "requested_by",
        ),
        pk=pk,
    )
    closing = reopen_request.closing

    if action not in ("approve", "reject"):
        messages.error(request, "Unknown reopen request action.")
        return redirect("/finance/#closing")
    if reopen_request.status != "PENDING":
        messages.error(request, "This reopen request has already been decided.")
        return redirect("/finance/#closing")
    if reopen_request.requested_by_id == request.user.id:
        messages.error(
            request,
            "You cannot review your own reopen request. "
            "An independent authorized officer must decide it.",
        )
        return redirect("/finance/#closing")

    decision_notes = request.POST.get("decision_notes", "").strip()
    if action == "reject" and len(decision_notes) < 5:
        messages.error(
            request,
            "Enter a rejection reason with at least 5 characters.",
        )
        return redirect("/finance/#closing")

    with transaction.atomic():
        reopen_request = TreasuryYearEndReopenRequest.objects.select_for_update().get(
            pk=reopen_request.pk
        )
        closing = TreasuryYearEndClosing.objects.select_for_update().get(
            pk=closing.pk
        )
        if reopen_request.status != "PENDING":
            messages.error(request, "This reopen request has already been decided.")
            return redirect("/finance/#closing")

        if action == "reject":
            reopen_request.status = "REJECTED"
            reopen_request.reviewed_by = request.user
            reopen_request.reviewed_at = timezone.now()
            reopen_request.decision_notes = decision_notes
            reopen_request.save(
                update_fields=[
                    "status",
                    "reviewed_by",
                    "reviewed_at",
                    "decision_notes",
                    "updated_at",
                ]
            )
            log(
                request,
                "REOPEN_REJECTED",
                closing,
                (
                    f"Reopen request #{reopen_request.pk} for FY "
                    f"{closing.fiscal_year} rejected. Reason: {decision_notes}"
                ),
            )
            notify_user(
                reopen_request.requested_by,
                actor=request.user,
                title=f"FY {closing.fiscal_year} reopen request rejected",
                message=f"The reopen request was rejected. Reason: {decision_notes}",
                target_url=f"{reverse('finance')}#closing",
                category="decision",
                related_object=reopen_request,
            )
            messages.warning(request, "The reopen request was rejected.")
            return redirect("/finance/#closing")

        if closing.status != "APPROVED":
            messages.error(
                request,
                "The closing is no longer approved, so it cannot be reopened.",
            )
            return redirect("/finance/#closing")

        blocker = year_end_reopen_blocker(closing.fiscal_year)
        if blocker:
            messages.error(request, blocker)
            return redirect("/finance/#closing")

        snapshot = {
            "revision_number": reopen_request.revision_number,
            "fiscal_year": closing.fiscal_year,
            "beginning_cash_on_hand": str(closing.beginning_cash_on_hand),
            "ending_cash_on_hand": str(closing.ending_cash_on_hand),
            "status": closing.status,
            "prepared_by_id": closing.prepared_by_id,
            "prepared_by": str(closing.prepared_by) if closing.prepared_by else None,
            "approved_by_id": closing.approved_by_id,
            "approved_by": str(closing.approved_by) if closing.approved_by else None,
            "approved_at": (
                closing.approved_at.isoformat()
                if closing.approved_at
                else None
            ),
            "remarks": closing.remarks,
            "created_at": closing.created_at.isoformat(),
            "updated_at": closing.updated_at.isoformat(),
        }
        reopen_request.status = "APPROVED"
        reopen_request.reviewed_by = request.user
        reopen_request.reviewed_at = timezone.now()
        reopen_request.decision_notes = decision_notes
        reopen_request.approved_snapshot = snapshot
        reopen_request.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "decision_notes",
                "approved_snapshot",
                "updated_at",
            ]
        )

        closing.status = "DRAFT"
        closing.prepared_by = None
        closing.approved_by = None
        closing.approved_at = None
        closing.remarks = (
            f"Reopened as revision {reopen_request.revision_number} "
            f"under approved request #{reopen_request.pk}. "
            "The prior approved snapshot is retained in the revision history."
        )
        closing.save(
            update_fields=[
                "status",
                "prepared_by",
                "approved_by",
                "approved_at",
                "remarks",
                "updated_at",
            ]
        )
        log(
            request,
            "REOPEN_APPROVED",
            closing,
            (
                f"Approved reopen request #{reopen_request.pk}. FY "
                f"{closing.fiscal_year} returned to Draft for revision "
                f"{reopen_request.revision_number}. {decision_notes}"
            ),
        )

        notify_user(
            reopen_request.requested_by,
            actor=request.user,
            title=f"FY {closing.fiscal_year} reopen request approved",
            message=(
                f"The approved closing was reopened as revision "
                f"{reopen_request.revision_number}."
            ),
            target_url=f"{reverse('finance')}#closing",
            category="decision",
            related_object=reopen_request,
        )

    messages.success(
        request,
        f"FY {closing.fiscal_year} was reopened. Its previous approval is "
        "preserved in revision history.",
    )
    return redirect("/finance/#closing")


@login_required
@require_POST
def treasury_year_end_closing_refresh(request, pk):
    if not can(request, *FINANCE_ENTRY):
        return forbidden(request)

    closing = get_object_or_404(TreasuryYearEndClosing, pk=pk)
    if closing.status != "DRAFT":
        messages.error(request, "Only draft closings can be refreshed.")
        return redirect("finance")

    readiness = build_year_end_readiness(
        closing.fiscal_year,
        ignore_closing_id=closing.pk,
    )
    if not readiness["can_approve"]:
        blocker = next(
            (row["detail"] for row in readiness["rows"] if not row["ready"]),
            "Resolve year-end readiness items before refreshing.",
        )
        messages.error(
            request,
            f"FY {closing.fiscal_year} cannot be refreshed yet: {blocker}",
        )
        return redirect("finance")

    opening_record = TreasuryOpeningBalance.objects.filter(
        fiscal_year=closing.fiscal_year
    ).first()
    if opening_record is None:
        messages.error(request, "The official opening balance is missing.")
        return redirect("finance")

    calculation = calculate_year_end_closing(
        closing.fiscal_year,
        opening_record.beginning_cash_on_hand,
    )
    old_beginning = closing.beginning_cash_on_hand
    old_ending = closing.ending_cash_on_hand
    closing.beginning_cash_on_hand = calculation["beginning_cash_on_hand"]
    closing.ending_cash_on_hand = calculation["ending_cash_on_hand"]
    closing.prepared_by = request.user
    closing.save(
        update_fields=[
            "beginning_cash_on_hand",
            "ending_cash_on_hand",
            "prepared_by",
            "updated_at",
        ]
    )
    log(
        request,
        "REFRESH",
        closing,
        (
            f"Draft closing refreshed. Beginning cash: {old_beginning} "
            f"to {closing.beginning_cash_on_hand}; ending cash: "
            f"{old_ending} to {closing.ending_cash_on_hand}."
        ),
    )
    messages.success(
        request,
        f"FY {closing.fiscal_year} draft refreshed. Review the new totals "
        "before independent approval.",
    )
    return redirect("finance")

@login_required
def treasury_year_end_closing_print(request, pk):
    if not can(request, *FINANCE_VIEW):
        return forbidden(request)

    from .models import BarangaySettings

    closing = get_object_or_404(
        TreasuryYearEndClosing.objects.select_related(
            "prepared_by",
            "approved_by",
        ),
        pk=pk,
    )

    barangay_settings = (
        BarangaySettings.objects.filter(pk=1).first()
    )

    return render(
        request,
        "core/treasury_year_end_closing_print.html",
        {
            "closing": closing,
            "barangay_settings": barangay_settings,
        },
    )

@login_required
def cash_management(request):
    if not can(request, *FINANCE_VIEW):
        return forbidden(request)

    from .fiscal_year import get_active_fiscal_year, fiscal_year_is_closed

    active_year = get_active_fiscal_year()
    active_fiscal_year_closed = fiscal_year_is_closed(active_year)

    # =========================================================
    # 1. GET BEGINNING CASH ON HAND
    # =========================================================
    opening_balance_record = (
        TreasuryOpeningBalance.objects.filter(
            fiscal_year=active_year
        ).first()
    )

    previous_closing = (
        TreasuryYearEndClosing.objects.filter(
            fiscal_year=active_year - 1,
            status="APPROVED",
        ).first()
    )

    opening_balance_warning = False

    if opening_balance_record:
        beginning_cash_on_hand = (
            opening_balance_record.beginning_cash_on_hand
        )
        opening_balance_source = "Official Opening Balance"

        if (
            previous_closing
            and opening_balance_record.carried_forward_from
            == active_year - 1
            and beginning_cash_on_hand
            != previous_closing.ending_cash_on_hand
        ):
            opening_balance_warning = True

    elif previous_closing:
        beginning_cash_on_hand = (
            previous_closing.ending_cash_on_hand
        )
        opening_balance_source = (
            f"Carried forward from FY {active_year - 1}"
        )

    else:
        beginning_cash_on_hand = Decimal("0.00")
        opening_balance_source = "No official opening balance found"
        opening_balance_warning = True

    # =========================================================
    # 2. CENTRALIZED TREASURY CALCULATION
    # =========================================================
    treasury_totals = calculate_year_end_closing(
        fiscal_year=active_year,
        beginning_cash_on_hand=beginning_cash_on_hand,
    )

    transaction_collections = treasury_totals[
        "financial_collections"
    ]
    certificate_collections = treasury_totals[
        "certificate_collections"
    ]
    total_collections = treasury_totals["total_collections"]

    total_disbursements = treasury_totals["cash_disbursements"]
    verified_deposits = treasury_totals["verified_deposits"]
    verified_deductions = treasury_totals["verified_deductions"]

    adjustment_increases = treasury_totals["adjustment_increases"]
    adjustment_decreases = treasury_totals["adjustment_decreases"]

    cash_on_hand = treasury_totals["ending_cash_on_hand"]

    # =========================================================
    # 3. PENDING CASH MANAGEMENT ENTRIES
    # =========================================================
    pending_items = (
        CashManagement.objects.filter(
            transaction_date__year=active_year,
            status="PENDING",
        )
        .select_related("entered_by")
        .order_by("-created_at")
    )

    # =========================================================
    # 4. TREASURY TRANSACTION REGISTER
    # =========================================================
    treasury_transactions = (
        FinancialTransaction.objects.filter(
            transaction_date__year=active_year,
        )
        .select_related(
            "entered_by",
            "approved_by",
        )
        .order_by("-transaction_date", "-id")[:300]
    )

    # =========================================================
    # 5. TEMPLATE CONTEXT
    # =========================================================
    context = {
        "active_fiscal_year": active_year,
        "active_fiscal_year_closed": active_fiscal_year_closed,

        "beginning_cash_on_hand": beginning_cash_on_hand,
        "opening_balance_source": opening_balance_source,
        "opening_balance_warning": opening_balance_warning,

        "transaction_collections": transaction_collections,
        "certificate_collections": certificate_collections,
        "total_collections": total_collections,

        "total_disbursements": total_disbursements,

        "verified_deposits": verified_deposits,
        "verified_deductions": verified_deductions,

        "adjustment_increases": adjustment_increases,
        "adjustment_decreases": adjustment_decreases,

        "cash_on_hand": cash_on_hand,

        "pending_items": pending_items,
        "treasury_transactions": treasury_transactions,

        "can_enter": can(request, *FINANCE_ENTRY),
        "can_approve": can(request, *FINANCE_APPROVE),
    }

    return render(
        request,
        "core/cash_management.html",
        context,
    )

@login_required
def cash_management_history(request):
    if not can(request, *FINANCE_VIEW):
        return forbidden(request)

    from .fiscal_year import get_active_fiscal_year

    active_year = get_active_fiscal_year()

    entries = (
        CashManagement.objects.filter(
            transaction_date__year=active_year
        )
        .select_related(
            "entered_by",
            "verified_by"
        )
        .order_by("-transaction_date", "-created_at")
    )

    # Date filters
    date_from = request.GET.get("date_from", "")
    date_to = request.GET.get("date_to", "")

    if date_from:
        entries = entries.filter(
            transaction_date__gte=date_from
        )

    if date_to:
        entries = entries.filter(
            transaction_date__lte=date_to
        )

    # Transaction type filter
    transaction_type = request.GET.get(
        "transaction_type", ""
    )

    if transaction_type:
        entries = entries.filter(
            transaction_type=transaction_type
        )

    # Status filter
    status = request.GET.get("status", "")

    if status:
        entries = entries.filter(
            status=status
        )

    # Summary totals - ALL filtered transaction statuses included
    totals = entries.aggregate(
        total_deposits=Sum(
            "amount",
            filter=Q(transaction_type="BANK_DEPOSIT")
        ),
        total_deductions=Sum(
            "amount",
            filter=Q(transaction_type="CASH_DEDUCTION")
        ),
    )

    total_transactions = entries.count()

    context = {
        "active_fiscal_year": active_year,
        "entries": entries,
        "date_from": date_from,
        "date_to": date_to,
        "selected_type": transaction_type,
        "selected_status": status,

        "total_deposits": (
            totals["total_deposits"]
            or Decimal("0.00")
        ),

        "total_deductions": (
            totals["total_deductions"]
            or Decimal("0.00")
        ),

        "total_transactions": total_transactions,
    }

    return render(
        request,
        "core/cash_management_history.html",
        context
    )

@login_required
def transaction_reference_preview(request):

    if not can(request, *FINANCE_ENTRY):
        return JsonResponse(
            {"error": "Permission denied"},
            status=403
        )

    kind = request.GET.get("kind")
    transaction_date = request.GET.get("transaction_date")

    if not kind:
        return JsonResponse({"reference_number": ""})

    prefixes = {
        "COLLECTION": "COL",
        "DISBURSEMENT": "DIS",
        "ADJUSTMENT": "ADJ",
    }

    prefix = prefixes.get(kind)

    if not prefix:
        return JsonResponse({"reference_number": ""})

    from datetime import date

    try:
        year = (
            date.fromisoformat(transaction_date).year
            if transaction_date
            else date.today().year
        )
    except ValueError:
        year = date.today().year

    last_transaction = (
        FinancialTransaction.objects
        .filter(
            kind=kind,
            transaction_date__year=year,
            reference_number__startswith=f"{prefix}-{year}-"
        )
        .order_by("-reference_number")
        .first()
    )

    if last_transaction and last_transaction.reference_number:
        try:
            last_number = int(
                last_transaction.reference_number.split("-")[-1]
            )
        except (ValueError, IndexError):
            last_number = 0
    else:
        last_number = 0

    next_number = last_number + 1

    reference_number = (
        f"{prefix}-{year}-{next_number:04d}"
    )

    return JsonResponse({
        "reference_number": reference_number
    })

@login_required
def transaction_create(request):
    if not can(request, *FINANCE_ENTRY):
        return forbidden(request)

    form = TransactionForm(request.POST or None)

    if not request.POST:
        form.fields["reference_number"].initial = (
            "Select transaction type to preview reference"
        )
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.entered_by = request.user
        obj.status = "DRAFT"

        # Save Collection Category
        if obj.kind == "COLLECTION":
            obj.collection_category = (
                form.cleaned_data.get("collection_category") or ""
            )
        else:
            obj.collection_category = ""

        obj.save()

        log(
            request,
            "CREATE",
            obj,
            "Financial transaction entered as draft"
        )

        notify_roles(
            FINANCE_APPROVE,
            actor=request.user,
            title="Treasury transaction needs approval",
            message=(
                f"{obj.get_kind_display()} transaction {obj.reference_number} "
                f"for ₱{obj.amount} is awaiting approval."
            ),
            target_url=reverse("finance"),
            category="action",
            related_object=obj,
        )

        messages.success(
            request,
            "Transaction saved as draft. "
            "It requires approval by a different authorized user."
        )

        return redirect("finance")

    return form_page(
        request,
        form,
        "New financial transaction",
        "finance"
    )

@login_required
def cash_management_reference_preview(request):
    if not can(request, *FINANCE_ENTRY):
        return JsonResponse(
            {"error": "Permission denied"},
            status=403,
        )

    transaction_type = request.GET.get("transaction_type")
    transaction_date = request.GET.get("transaction_date")

    if not transaction_type:
        return JsonResponse({"reference_number": ""})

    prefixes = {
        "BANK_DEPOSIT": "DEP",
        "CASH_DEDUCTION": "CDT",
    }

    prefix = prefixes.get(transaction_type)

    if not prefix:
        return JsonResponse({"reference_number": ""})

    from datetime import date

    try:
        year = (
            date.fromisoformat(transaction_date).year
            if transaction_date
            else date.today().year
        )
    except ValueError:
        year = date.today().year

    last_entry = (
        CashManagement.objects
        .filter(
            transaction_type=transaction_type,
            transaction_date__year=year,
            reference_number__startswith=f"{prefix}-{year}-",
        )
        .order_by("-reference_number")
        .first()
    )

    if last_entry and last_entry.reference_number:
        try:
            last_number = int(
                last_entry.reference_number.split("-")[-1]
            )
        except (ValueError, IndexError):
            last_number = 0
    else:
        last_number = 0

    next_number = last_number + 1

    reference_number = (
        f"{prefix}-{year}-{next_number:04d}"
    )

    return JsonResponse({
        "reference_number": reference_number
    })

@login_required
def treasury_transaction_create(request):
    if not can(request, *FINANCE_ENTRY):
        return forbidden(request)

    financial_types = {
        "COLLECTION",
        "DISBURSEMENT",
        "ADJUSTMENT",
    }

    cash_types = {
        "BANK_DEPOSIT",
        "CASH_DEDUCTION",
    }

    transaction_types = [
        ("COLLECTION", "Collection"),
        ("DISBURSEMENT", "Disbursement"),
        ("ADJUSTMENT", "Adjustment"),
        ("BANK_DEPOSIT", "Bank Deposit"),
        ("CASH_DEDUCTION", "Cash Deduction"),
    ]

    entry_type = (
        request.POST.get("entry_type", "")
        if request.method == "POST"
        else request.GET.get("type", "")
    )

    if entry_type not in financial_types | cash_types:
        return render(
            request,
            "core/treasury_transaction_form.html",
            {
                "transaction_types": transaction_types,
                "entry_type": "",
                "form": None,
            },
        )

    if entry_type in financial_types:
        data = request.POST.copy() if request.method == "POST" else None

        if data is not None:
            # The selected transaction type is controlled by the server.
            data["kind"] = entry_type

        form = TransactionForm(
            data,
            request.FILES if request.method == "POST" else None,
        )

        if request.method == "POST" and form.is_valid():
            transaction = form.save(commit=False)
            transaction.entered_by = request.user
            transaction.status = "DRAFT"

            if entry_type != "COLLECTION":
                transaction.collection_category = ""

            if entry_type != "DISBURSEMENT":
                transaction.payment_source = ""
            if entry_type != "ADJUSTMENT":
                transaction.adjustment_direction = ""
                transaction.adjustment_reason = ""
                transaction.supporting_document = None
            transaction.save()

            log(
                request,
                "CREATE",
                transaction,
                f"Created {entry_type.lower()} through unified treasury entry.",
            )

            notify_roles(
                FINANCE_APPROVE,
                actor=request.user,
                title="Treasury transaction needs approval",
                message=(
                    f"{transaction.get_kind_display()} transaction "
                    f"{transaction.reference_number} for ₱{transaction.amount} "
                    "is awaiting approval."
                ),
                target_url=reverse("finance"),
                category="action",
                related_object=transaction,
            )

            messages.success(
                request,
                "Treasury transaction submitted successfully for approval.",
            )
            return redirect("finance")

    else:
        data = request.POST.copy() if request.method == "POST" else None

        if data is not None:
            # The selected cash-management type is controlled by the server.
            data["transaction_type"] = entry_type

        form = CashManagementForm(
            data,
            request.FILES if request.method == "POST" else None,
        )

        if request.method == "POST" and form.is_valid():
            cash_entry = form.save(commit=False)
            cash_entry.entered_by = request.user
            cash_entry.status = "PENDING"
            cash_entry.verified_by = None
            cash_entry.verified_at = None
            cash_entry.save()

            log(
                request,
                "CREATE",
                cash_entry,
                f"Created {entry_type.lower()} through unified treasury entry.",
            )

            notify_roles(
                FINANCE_APPROVE,
                actor=request.user,
                title="Cash entry needs independent verification",
                message=(
                    f"Cash management entry {cash_entry.reference_number} "
                    "is waiting for verification."
                ),
                target_url=f"{reverse('finance')}#cash-management",
                category="action",
                related_object=cash_entry,
            )

            messages.success(
                request,
                "Cash management entry submitted successfully for verification.",
            )
            return redirect("finance")

    return render(
        request,
        "core/treasury_transaction_form.html",
        {
            "transaction_types": transaction_types,
            "entry_type": entry_type,
            "form": form,
        },
    )


@login_required
def treasury_year_end_closing_create(request):
    if not can(request, *FINANCE_ENTRY):
        return forbidden(request)

    from .fiscal_year import get_active_fiscal_year

    active_year = get_active_fiscal_year()

    readiness = build_year_end_readiness(active_year)
    if not readiness["can_prepare"]:
        blocker = next(
            (row["detail"] for row in readiness["rows"] if not row["ready"]),
            "Resolve year-end readiness items before preparation.",
        )
        messages.error(
            request,
            f"FY {active_year} cannot be prepared yet: {blocker}",
        )
        return redirect("/finance/#closing")

    if request.method == "POST":
        form = TreasuryYearEndClosingForm(
            request.POST,
            active_year=active_year,
        )
    else:
        form = TreasuryYearEndClosingForm(
            active_year=active_year,
        )

    # =====================================================
    # 1. DETERMINE OFFICIAL BEGINNING CASH ON HAND
    # =====================================================
    opening_record = TreasuryOpeningBalance.objects.filter(
        fiscal_year=active_year
    ).first()

    previous_closing = TreasuryYearEndClosing.objects.filter(
        fiscal_year=active_year - 1,
        status="APPROVED",
    ).first()

    if opening_record:
        beginning_cash = opening_record.beginning_cash_on_hand
        opening_balance_source = "Official Opening Balance"

    elif previous_closing:
        beginning_cash = previous_closing.ending_cash_on_hand
        opening_balance_source = (
            f"Carried forward from FY {active_year - 1}"
        )

    else:
        beginning_cash = Decimal("0.00")
        opening_balance_source = (
            "No official opening balance found"
        )

    # =====================================================
    # 2. CALCULATE LIVE YEAR-END CLOSING PREVIEW
    # =====================================================
    closing_preview = calculate_year_end_closing(
        fiscal_year=active_year,
        beginning_cash_on_hand=beginning_cash,
    )

    # =====================================================
    # 3. SAVE YEAR-END CLOSING
    # =====================================================
    if request.method == "POST" and form.is_valid():
        fiscal_year = active_year
        previous_year = fiscal_year - 1

        try:
            with transaction.atomic():

                if TreasuryYearEndClosing.objects.filter(
                    fiscal_year=fiscal_year
                ).exists():
                    raise ValueError(
                        f"A Year-End Closing record already exists "
                        f"for FY {fiscal_year}."
                    )

                previous_closing = (
                    TreasuryYearEndClosing.objects.filter(
                        fiscal_year=previous_year
                    ).first()
                )

                if previous_closing:
                    if previous_closing.status != "APPROVED":
                        raise ValueError(
                            f"FY {previous_year} must be approved "
                            "before preparing the current year's closing."
                        )

                    opening_amount = (
                        previous_closing.ending_cash_on_hand
                    )

                    opening_record, created = (
                        TreasuryOpeningBalance.objects.get_or_create(
                            fiscal_year=fiscal_year,
                            defaults={
                                "beginning_cash_on_hand": opening_amount,
                                "carried_forward_from": previous_year,
                                "remarks": (
                                    f"Automatically carried forward "
                                    f"from approved FY {previous_year}."
                                ),
                                "created_by": request.user,
                            },
                        )
                    )

                    if (
                        opening_record.carried_forward_from
                        != previous_year
                        or opening_record.beginning_cash_on_hand
                        != opening_amount
                    ):
                        raise ValueError(
                            "The existing opening balance does not "
                            "match the previous approved closing. "
                            "Please review the treasury records."
                        )

                else:
                    earlier_closing_exists = (
                        TreasuryYearEndClosing.objects.filter(
                            fiscal_year__lt=fiscal_year
                        ).exists()
                    )

                    if earlier_closing_exists:
                        raise ValueError(
                            f"FY {previous_year} closing is missing. "
                            "Complete the previous fiscal year first."
                        )

                    opening_record, created = (
                        TreasuryOpeningBalance.objects.get_or_create(
                            fiscal_year=fiscal_year,
                            defaults={
                                "beginning_cash_on_hand": Decimal("0.00"),
                                "carried_forward_from": None,
                                "remarks": (
                                    "Initial official opening balance."
                                ),
                                "created_by": request.user,
                            },
                        )
                    )

                # Recalculate using the official saved opening balance.
                calculation = calculate_year_end_closing(
                    fiscal_year,
                    opening_record.beginning_cash_on_hand,
                )

                closing = form.save(commit=False)

                closing.fiscal_year = fiscal_year
                closing.beginning_cash_on_hand = (
                    calculation["beginning_cash_on_hand"]
                )
                closing.ending_cash_on_hand = (
                    calculation["ending_cash_on_hand"]
                )
                closing.status = "DRAFT"
                closing.prepared_by = request.user
                closing.approved_by = None
                closing.approved_at = None
                closing.save()

                log(
                    request,
                    "CREATE",
                    closing,
                    (
                        f"Prepared Year-End Closing for FY "
                        f"{fiscal_year}. Ending Cash on Hand: "
                        f"{closing.ending_cash_on_hand}."
                    ),
                )

                notify_roles(
                    FINANCE_APPROVE,
                    actor=request.user,
                    title=f"FY {fiscal_year} closing needs approval",
                    message=(
                        f"A year-end closing draft was prepared with ending "
                        f"cash on hand of ₱{closing.ending_cash_on_hand}."
                    ),
                    target_url=f"{reverse('finance')}#closing",
                    category="action",
                    related_object=closing,
                )

            messages.success(
                request,
                (
                    f"Year-End Closing for FY {fiscal_year} "
                    "prepared successfully. It is awaiting "
                    "independent approval."
                ),
            )

            return redirect("/finance/#closing")

        except ValueError as exc:
            form.add_error(None, str(exc))

    # =====================================================
    # 4. DISPLAY FORM AND CALCULATION PREVIEW
    # =====================================================
    return render(
        request,
        "core/treasury_year_end_closing_form.html",
        {
            "form": form,
            "active_fiscal_year": active_year,
            "closing_preview": closing_preview,
            "opening_balance_source": opening_balance_source,
        },
    )

@login_required
def cash_management_create(request):
    if not can(request, *FINANCE_ENTRY):
        return forbidden(request)

    form = CashManagementForm(request.POST or None, request.FILES or None)

    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.entered_by = request.user
        obj.status = "PENDING"
        obj.verified_by = None
        obj.verified_at = None
        obj.save()

        log(
            request,
            "CREATE",
            obj,
            "Cash management entry submitted for verification."
        )

        notify_roles(
            FINANCE_APPROVE,
            actor=request.user,
            title="Cash entry needs independent verification",
            message=(
                f"Cash management entry {obj.reference_number} is waiting "
                "for verification."
            ),
            target_url=f"{reverse('finance')}#cash-management",
            category="action",
            related_object=obj,
        )

        messages.success(
            request,
            "Cash management entry saved. "
            "It is awaiting verification by the Punong Barangay."
        )

        return redirect("finance")

    return form_page(
        request,
        form,
        "New Cash Management Entry",
        "finance"
    )

@login_required
@require_POST
def cash_management_transition(request, pk, action):
    # Only the Punong Barangay or authorized administrator
    # can verify or reject cash management entries.
    if not can(request, *FINANCE_APPROVE):
        return forbidden(request)

    obj = get_object_or_404(CashManagement, pk=pk)

    from .fiscal_year import fiscal_year_is_closed
    if fiscal_year_is_closed(obj.transaction_date.year):
        messages.error(
            request,
            f"FY {obj.transaction_date.year} is closed. This cash entry "
            "cannot be changed.",
        )
        return redirect("finance")

    # Only pending entries may be processed.
    if obj.status != "PENDING":
        messages.error(
            request,
            "Only pending cash management entries can be verified."
        )
        return redirect("finance")

    # Prevent users from approving their own entries.
    if obj.entered_by_id == request.user.id:
        messages.error(
            request,
            "You cannot verify your own cash management entry. "
            "An independent authorized officer must verify it."
        )
        return redirect("finance")

    # ==========================================
    # KAPITAN: VERIFY CASH MANAGEMENT ENTRY
    # ==========================================
    if action == "verify":

        obj.status = "VERIFIED"
        obj.verified_by = request.user
        obj.verified_at = timezone.now()
        obj.verification_remarks = request.POST.get(
            "remarks", ""
        ).strip()

        obj.save(
            update_fields=[
                "status",
                "verified_by",
                "verified_at",
                "verification_remarks",
                "updated_at",
            ]
        )

        log(
            request,
            "VERIFY",
            obj,
            "Cash management entry independently verified."
        )
        notify_user(
            obj.entered_by,
            actor=request.user,
            title="Cash management entry verified",
            message=f"Entry {obj.reference_number} was independently verified.",
            target_url=f"{reverse('finance')}#cash-management",
            category="decision",
            related_object=obj,
        )

        messages.success(
            request,
            "Cash management entry successfully verified."
        )

    # ==========================================
    # KAPITAN: REJECT CASH MANAGEMENT ENTRY
    # ==========================================
    elif action == "reject":

        remarks = request.POST.get(
            "remarks", ""
        ).strip()

        if not remarks:
            messages.error(
                request,
                "Please provide a reason for rejecting this entry."
            )
            return redirect("finance")

        obj.status = "REJECTED"
        obj.verified_by = request.user
        obj.verified_at = timezone.now()
        obj.verification_remarks = remarks

        obj.save(
            update_fields=[
                "status",
                "verified_by",
                "verified_at",
                "verification_remarks",
                "updated_at",
            ]
        )

        log(
            request,
            "REJECT",
            obj,
            f"Cash management entry rejected: {remarks}"
        )
        notify_user(
            obj.entered_by,
            actor=request.user,
            title="Cash management entry rejected",
            message=f"Entry {obj.reference_number} was rejected. Reason: {remarks}",
            target_url=f"{reverse('finance')}#cash-management",
            category="decision",
            related_object=obj,
        )

        messages.warning(
            request,
            "Cash management entry has been rejected."
        )

    # ==========================================
    # INVALID ACTION
    # ==========================================
    else:
        messages.error(
            request,
            "Invalid verification action."
        )

    # Return to the integrated Treasury Management page.
    return redirect("finance")

@login_required
@require_POST
def finance_transition(request, pk, action):
    if not can(request, *FINANCE_VIEW):
        return forbidden(request)

    obj = get_object_or_404(FinancialTransaction, pk=pk)

    from .fiscal_year import fiscal_year_is_closed
    if fiscal_year_is_closed(obj.transaction_date.year):
        messages.error(
            request,
            f"FY {obj.transaction_date.year} is closed. This transaction "
            "cannot be changed.",
        )
        return redirect("finance")

    # POST: requires authorized independent approver
    if action == "post":
        if not can(request, *FINANCE_APPROVE):
            return forbidden(request)

        if obj.status != "DRAFT":
            messages.error(request, "Only draft transactions can be posted.")

        elif obj.entered_by_id == request.user.id:
            messages.error(
                request,
                "You cannot approve your own transaction. "
                "An independent authorized approver is required."
            )

        else:
            obj.status = "POSTED"
            obj.approved_by = request.user
            obj.save(
                update_fields=["status", "approved_by", "updated_at"]
            )

            log(
                request,
                "POST",
                obj,
                "Financial transaction posted by independent approver."
            )

            notify_user(
                obj.entered_by,
                actor=request.user,
                title="Treasury transaction approved",
                message=(
                    f"Transaction {obj.reference_number} for ₱{obj.amount} "
                    "was approved and posted."
                ),
                target_url=reverse("finance"),
                category="decision",
                related_object=obj,
            )

            messages.success(request, "Transaction posted successfully.")

    # RECONCILE: requires authorized treasury staff
    elif action == "reconcile":
        if not can(request, *FINANCE_ENTRY):
            return forbidden(request)

        if obj.status != "POSTED":
            messages.error(
                request,
                "Only posted transactions can be reconciled."
            )

        else:
            obj.status = "RECONCILED"
            obj.save(update_fields=["status", "updated_at"])

            log(
                request,
                "RECONCILE",
                obj,
                "Financial transaction reconciled."
            )

            notify_user(
                obj.entered_by,
                actor=request.user,
                title="Treasury transaction reconciled",
                message=f"Transaction {obj.reference_number} was reconciled.",
                target_url=reverse("finance"),
                category="update",
                related_object=obj,
            )

            messages.success(request, "Transaction reconciled successfully.")

    # VOID: requires authorized approver and documented reason
    elif action == "void":
        if not can(request, *FINANCE_APPROVE):
            return forbidden(request)

        void_reason = request.POST.get("void_reason", "").strip()

        if obj.status not in ("DRAFT", "POSTED"):
            messages.error(
                request,
                "Only draft or posted transactions can be voided."
            )

        elif not void_reason:
            messages.error(
                request,
                "A reason is required before voiding a transaction."
            )

        else:
            obj.status = "VOID"
            obj.save(update_fields=["status", "updated_at"])

            log(
                request,
                "VOID",
                obj,
                f"Financial transaction voided. Reason: {void_reason}"
            )

            notify_user(
                obj.entered_by,
                actor=request.user,
                title="Treasury transaction voided",
                message=(
                    f"Transaction {obj.reference_number} was voided. "
                    f"Reason: {void_reason}"
                ),
                target_url=reverse("finance"),
                category="decision",
                related_object=obj,
            )

            messages.success(request, "Transaction voided successfully.")

    else:
        messages.error(request, "Unknown transaction action.")

    return redirect("finance")


@login_required
def cases(request):
    if not can(request, *CASES):
        return forbidden(request)

    from .fiscal_year import get_active_fiscal_year

    active_year = get_active_fiscal_year()
    supervisor = is_case_supervisor(request)
    now = timezone.now()
    selected_year = request.GET.get("year", "all").strip()
    search = request.GET.get("q", "").strip()[:120]
    selected_status = request.GET.get("status", "").strip().upper()
    date_from = request.GET.get("date_from", "").strip()[:10]
    date_to = request.GET.get("date_to", "").strip()[:10]
    queue = request.GET.get("queue", "attention").strip().lower()
    if queue not in {"attention", "all", "closed"}:
        queue = "attention"

    base_items = BarangayCase.objects.all()

    if not supervisor:
        base_items = base_items.filter(
            assignments__assigned_to=request.user,
            assignments__is_active=True,
        ).distinct()

    open_statuses = ["FILED", "SCHEDULED", "IN_PROGRESS", "REFERRED"]
    followup_statuses = ["PENDING", "PARTIAL", "BREACHED"]
    attention_query = Q(status__in=open_statuses) | Q(
        status="SETTLED",
        settlements__outcome="SETTLED",
        settlements__compliance_status__in=followup_statuses,
    )
    closed_items = base_items.filter(status__in=["SETTLED", "CLOSED"]).exclude(
        status="SETTLED",
        settlements__outcome="SETTLED",
        settlements__compliance_status__in=followup_statuses,
    ).distinct()

    summary = {
        "needs_attention": base_items.filter(attention_query).distinct().count(),
        "all_cases": base_items.count(),
        "closed_cases": closed_items.count(),
        "hearings_soon": CaseHearing.objects.filter(
            case__in=base_items,
            status="SCHEDULED",
            scheduled_at__gte=now,
            scheduled_at__lt=now + timedelta(days=8),
        ).count(),
    }

    items = base_items
    if queue == "attention":
        items = items.filter(attention_query)
    elif queue == "closed":
        items = items.filter(status__in=["SETTLED", "CLOSED"]).exclude(
            status="SETTLED",
            settlements__outcome="SETTLED",
            settlements__compliance_status__in=followup_statuses,
        )

    if selected_year and selected_year.lower() != "all":
        try:
            items = items.filter(created_at__year=int(selected_year))
        except (TypeError, ValueError):
            selected_year = "all"

    if selected_status in dict(BarangayCase.STATUS):
        items = items.filter(status=selected_status)
    else:
        selected_status = ""

    if search:
        items = items.filter(
            Q(case_number__icontains=search)
            | Q(case_type__icontains=search)
            | Q(parties_summary__icontains=search)
            | Q(parties__full_name__icontains=search)
        )

    if date_from:
        try:
            items = items.filter(
                created_at__date__gte=datetime.date.fromisoformat(date_from)
            )
        except ValueError:
            date_from = ""

    if date_to:
        try:
            items = items.filter(
                created_at__date__lte=datetime.date.fromisoformat(date_to)
            )
        except ValueError:
            date_to = ""

    workflow_settlements = CaseSettlement.objects.order_by("-created_at")
    items = items.distinct().prefetch_related(
        Prefetch(
            "assignments",
            queryset=CaseAssignment.objects.filter(is_active=True).select_related(
                "assigned_to"
            ),
            to_attr="active_assignments",
        ),
        Prefetch(
            "parties",
            queryset=CaseParty.objects.all().order_by("party_type", "full_name"),
            to_attr="case_parties",
        ),
        Prefetch(
            "hearings",
            queryset=CaseHearing.objects.prefetch_related(
                "attendance_records"
            ).order_by("scheduled_at"),
            to_attr="workflow_hearings",
        ),
        Prefetch(
            "summons_records",
            queryset=CaseSummons.objects.select_related("respondent", "hearing"),
            to_attr="workflow_summons",
        ),
        Prefetch(
            "proceedings",
            queryset=CaseProceeding.objects.select_related("hearing"),
            to_attr="workflow_proceedings",
        ),
        Prefetch(
            "settlements",
            queryset=workflow_settlements,
            to_attr="workflow_settlements",
        ),
    ).order_by("-created_at", "-pk")
    paginator = Paginator(items, 25)
    page_obj = paginator.get_page(request.GET.get("page", 1))
    page_items = list(page_obj.object_list)
    for case in page_items:
        case.followup_settlements = sorted(
            [
                settlement for settlement in case.workflow_settlements
                if settlement.outcome == "SETTLED"
                and settlement.compliance_status in followup_statuses
            ],
            key=lambda settlement: (
                settlement.compliance_deadline is None,
                settlement.compliance_deadline or datetime.date.max,
            ),
        )
        workflow = build_case_workflow(case, now=now)
        case.next_action = workflow["next_action"]
        case.next_hearing = next(
            (
                hearing for hearing in case.workflow_hearings
                if hearing.status == "SCHEDULED" and hearing.scheduled_at >= now
            ),
            None,
        )

    year_options = [year.year for year in BarangayCase.objects.dates(
        "created_at", "year", order="DESC"
    )]
    if active_year not in year_options:
        year_options.insert(0, active_year)

    return render(
        request,
        "core/cases.html",
        {
            "items": page_items,
            "page_obj": page_obj,
            "year_options": year_options,
            "selected_year": selected_year,
            "selected_status": selected_status,
            "search": search,
            "date_from": date_from,
            "date_to": date_to,
            "is_case_supervisor": supervisor,
            "status_choices": BarangayCase.STATUS,
            "total_count": paginator.count,
            "summary": summary,
            "case_queue": queue,
            "active_fiscal_year": active_year,
        },
    )

@login_required
def case_create(request):
    if not is_case_supervisor(request):
        return forbidden(request)

    form = CaseForm(request.POST or None)

    party_formset = CasePartyFormSet(
        request.POST or None,
        prefix="parties",
        initial=[
            {"party_type": "COMPLAINANT"},
            {"party_type": "RESPONDENT"},
        ],
    )

    if request.method == "POST":
        if form.is_valid() and party_formset.is_valid():

            submitted_parties = [
                party_form.cleaned_data
                for party_form in party_formset.forms
                if party_form.cleaned_data
                and not party_form.cleaned_data.get("DELETE", False)
            ]

            complainants = [
                party for party in submitted_parties
                if party.get("party_type") == "COMPLAINANT"
            ]

            respondents = [
                party for party in submitted_parties
                if party.get("party_type") == "RESPONDENT"
            ]

            if not complainants:
                form.add_error(
                    None,
                    "At least one complainant is required."
                )

            if not respondents:
                form.add_error(
                    None,
                    "At least one respondent is required."
                )

            if complainants and respondents:

                try:
                    with transaction.atomic():

                        current_year = timezone.localdate().year
                        prefix = f"BRC-{current_year}-"

                        existing_numbers = BarangayCase.objects.filter(
                            case_number__startswith=prefix
                        ).values_list("case_number", flat=True)

                        sequence = 1

                        for number in existing_numbers:
                            try:
                                existing_sequence = int(
                                    number.rsplit("-", 1)[1]
                                )
                                sequence = max(
                                    sequence,
                                    existing_sequence + 1
                                )
                            except (ValueError, IndexError):
                                continue

                        case_number = (
                            f"{prefix}{sequence:04d}"
                        )

                        obj = form.save(commit=False)
                        obj.case_number = case_number
                        obj.parties_summary = ", ".join(
                            party["full_name"]
                            for party in submitted_parties
                        )[:250]
                        obj.created_by = request.user
                        obj.status = "FILED"
                        obj.save()

                        primary_party_types = set()
                        for party_data in submitted_parties:
                            party_type = party_data["party_type"]
                            is_primary = party_type not in primary_party_types
                            primary_party_types.add(party_type)

                            CaseParty.objects.create(
                                case=obj,
                                party_type=party_type,
                                resident=party_data.get("resident"),
                                full_name=party_data["full_name"],
                                contact_number=party_data.get(
                                    "contact_number", ""
                                ),
                                address=party_data.get("address", ""),
                                is_primary=is_primary,
                                notes=party_data.get("notes", ""),
                            )

                        log(
                            request,
                            "CREATE",
                            obj,
                            "Barangay case and parties registered."
                        )
                        notify_roles(
                            (*SECRETARY, "Punong Barangay"),
                            actor=request.user,
                            title=f"Case {case_number} needs initial review",
                            message=(
                                f"A new {obj.case_type.lower()} case was filed "
                                "and is ready for initial review and mediation planning."
                            ),
                            target_url=reverse("case_detail", args=[obj.pk]),
                            category="action",
                            related_object=obj,
                        )

                    messages.success(
                        request,
                        f"Case {case_number} successfully registered."
                    )

                    return redirect("cases")

                except IntegrityError:
                    messages.error(
                        request,
                        "The case could not be saved because of a "
                        "database conflict. Please try again."
                    )

    return render(
        request,
        "core/case_form.html",
        {
            "form": form,
            "party_formset": party_formset,
            "title": "Register KP Complaint",
            "back_url": "cases",
        },
    )

@login_required
def case_detail(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    case = get_object_or_404(
        BarangayCase,
        pk=pk,
    )
    if not can_access_case(request, case):
        return forbidden(request)

    # Confidential Case Notes Access Control
    allowed_roles = [
        "Punong Barangay",
        "Barangay Secretary",
    ]

    can_view_confidential_notes = can(
        request,
        *allowed_roles,
    )

    if not can_view_confidential_notes:
        is_assigned_lupon = (
            can(request, "Lupon Personnel")
            and CaseAssignment.objects.filter(
                case=case,
                assigned_to=request.user,
                is_active=True,
            ).exists()
        )

        can_view_confidential_notes = is_assigned_lupon

    # Audit log for authorized viewing of confidential case notes
    if can_view_confidential_notes:
        log(
            request,
            "VIEW_CONFIDENTIAL_NOTES",
            case,
            f"Confidential case notes viewed for case {case.case_number}.",
        )

    parties = list(case.parties.all().order_by(
        "party_type",
        "-is_primary",
        "full_name",
    ))

    assignments = list(case.assignments.select_related(
        "assigned_to",
        "assigned_by",
    ).order_by(
        "-assigned_at",
    ))

    # Retrieve all hearing schedules for the case.
    hearings = list(case.hearings.select_related(
        "created_by",
    ).prefetch_related(
        Prefetch(
            "attendance_records",
            queryset=CaseHearingAttendance.objects.select_related("party").order_by(
                "party__party_type", "party__full_name"
            ),
        )
    ).order_by("-scheduled_at"))

    # Retrieve the next upcoming scheduled hearing.
    next_hearing = (
        case.hearings.filter(
            status="SCHEDULED",
            scheduled_at__gte=timezone.now(),
        )
        .order_by("scheduled_at")
        .first()
    )

    proceedings = list(case.proceedings.select_related(
        "recorded_by",
        "hearing",
    ).order_by("-proceeding_date"))

    settlements = list(case.settlements.select_related(
        "prepared_by",
    ).order_by("-settlement_date"))

    summons_records = list(case.summons_records.select_related(
        "respondent", "hearing", "prepared_by"
    ).order_by("-created_at"))

    documents = list(case.documents.select_related(
        "uploaded_by",
    ).order_by("-created_at"))

    case.active_assignments = [item for item in assignments if item.is_active]
    case.case_parties = parties
    case.workflow_hearings = hearings
    case.workflow_summons = summons_records
    case.workflow_proceedings = proceedings
    case.workflow_settlements = settlements
    case.followup_settlements = sorted([
        item for item in settlements
        if item.outcome == "SETTLED"
        and item.compliance_status in {"PENDING", "PARTIAL", "BREACHED"}
    ], key=lambda item: (
        item.compliance_deadline is None,
        item.compliance_deadline or datetime.date.max,
    ))
    case_workflow = build_case_workflow(
        case,
    )

    return render(
        request,
        "core/case_detail.html",
        {
            "case": case,
            "parties": parties,
            "assignments": assignments,
            "hearings": hearings,
            "next_hearing": next_hearing,
            "proceedings": proceedings,
            "settlements": settlements,
            "summons_records": summons_records,
            "documents": documents,
            "can_view_confidential_notes": can_view_confidential_notes,
            "can_manage_case_assignments": is_case_supervisor(request),
            "case_workflow": case_workflow,
            "case_timeline": build_case_timeline(case, case_workflow),
            "today": timezone.localdate(),
        },
    )

# ============================================================
# PRINT BARANGAY CASE SUMMONS (KP FORM NO. 9 STYLE)
# Insert this view in core/views.py, after case_print().
# Existing imports already used by this project:
# login_required, messages, timezone, get_object_or_404,
# redirect, render, and log.
# ============================================================

@login_required
def case_summons(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    case = get_object_or_404(BarangayCase, pk=pk)
    if not can_access_case(request, case):
        return forbidden(request)
    if case.status in ["SETTLED", "CLOSED"]:
        messages.warning(request, "Summons cannot be prepared for a finalized case.")
        return redirect("case_detail", pk=case.pk)

    prepare_form = CaseSummonsPrepareForm(
        request.POST if request.method == "POST" else None,
        case=case,
    )
    if request.method == "POST" and prepare_form.is_valid():
        respondent = prepare_form.cleaned_data["respondent"]
        hearing = prepare_form.cleaned_data["hearing"]
        summons_record, created = CaseSummons.objects.get_or_create(
            respondent=respondent,
            hearing=hearing,
            defaults={
                "case": case,
                "prepared_by": request.user,
            },
        )
        log(
            request,
            "PREPARE_CASE_SUMMONS" if created else "REPRINT_CASE_SUMMONS",
            case,
            f"Prepared summons for respondent {respondent.full_name} "
            f"for hearing #{hearing.pk} on {hearing.scheduled_at:%Y-%m-%d %H:%M}.",
        )
        complainants = case.parties.filter(
            party_type="COMPLAINANT"
        ).order_by("-is_primary", "full_name")

        return render(
            request,
            "core/case_summons.html",
            {
                "case": case,
                "respondent": respondent,
                "hearing": hearing,
                "complainants": complainants,
                "issued_on": timezone.localdate(),
                "summons_record": summons_record,
                "is_preview": True,
            },
        )

    return render(
        request,
        "core/case_summons.html",
        {
            "case": case,
            "respondents": case.parties.filter(
                party_type="RESPONDENT"
            ).order_by("-is_primary", "full_name"),
            "hearings": case.hearings.filter(
                status="SCHEDULED",
                scheduled_at__gte=timezone.now(),
            ).order_by("scheduled_at"),
            "prepare_form": prepare_form,
            "is_preview": False,
        },
    )


@login_required
def case_summons_service_update(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    summons = get_object_or_404(
        CaseSummons.objects.select_related("case", "respondent", "hearing"),
        pk=pk,
    )
    case = summons.case
    if not can_access_case(request, case):
        return forbidden(request)

    if request.method == "POST":
        form = CaseSummonsServiceForm(request.POST, instance=summons)
        if form.is_valid():
            changed = form.has_changed()
            summons = form.save()
            log(
                request,
                "UPDATE_SUMMONS_SERVICE_RETURN",
                case,
                f"Summons #{summons.pk} service status: {summons.service_status}; "
                f"return filed: {bool(summons.return_filed_at)}.",
            )
            if changed:
                assigned_users = [
                    assignment.assigned_to
                    for assignment in CaseAssignment.objects.filter(
                        case=case,
                        is_active=True,
                    ).select_related("assigned_to")
                ]
                notify_users(
                    assigned_users,
                    actor=request.user,
                    title=f"Summons service updated: {case.case_number}",
                    message=(
                        f"Service status for {summons.respondent.full_name} is "
                        f"{summons.get_service_status_display().lower()}; "
                        f"officer's return "
                        f"{'has been filed' if summons.return_filed_at else 'is not yet filed'}."
                    ),
                    target_url=reverse("case_detail", args=[case.pk]),
                    category="update",
                    related_object=case,
                )
            messages.success(request, "Summons service and return details were saved.")
            return redirect(f"{reverse('case_detail', args=[case.pk])}#case-summons-records")
    else:
        form = CaseSummonsServiceForm(instance=summons)

    return render(
        request,
        "core/case_summons_service_form.html",
        {"form": form, "case": case, "summons": summons},
    )

@login_required
def case_print(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    case = get_object_or_404(BarangayCase, pk=pk)
    if not can_access_case(request, case):
        return forbidden(request)

    # Confidential notes access control
    can_view_confidential_notes = can(
        request,
        "System Administrator",
        "Punong Barangay",
        "Barangay Secretary",
    )

    if not can_view_confidential_notes:
        is_assigned_lupon = (
            can(request, "Lupon Personnel")
            and CaseAssignment.objects.filter(
                case=case,
                assigned_to=request.user,
                is_active=True,
            ).exists()
        )

        can_view_confidential_notes = is_assigned_lupon

    parties = case.parties.all().order_by(
        "party_type",
        "-is_primary",
        "full_name",
    )

    assignments = case.assignments.select_related(
        "assigned_to",
        "assigned_by",
    ).order_by("-assigned_at")

    hearings = case.hearings.select_related(
        "created_by",
    ).order_by("-scheduled_at")

    proceedings = case.proceedings.select_related(
        "recorded_by",
        "hearing",
    ).order_by("-proceeding_date")

    settlements = case.settlements.select_related(
        "prepared_by",
    ).order_by("-settlement_date")

    documents = case.documents.select_related(
        "uploaded_by",
    ).order_by("-created_at")

    # Audit log
    log(
        request,
        "PRINT_CASE_DETAILS",
        case,
        f"Printed case details for {case.case_number}.",
    )

    return render(
        request,
        "core/case_print.html",
        {
            "case": case,
            "parties": parties,
            "assignments": assignments,
            "hearings": hearings,
            "proceedings": proceedings,
            "settlements": settlements,
            "documents": documents,
            "can_view_confidential_notes":
                can_view_confidential_notes,
        },
    )

@login_required
def case_assign(request, pk):
    if not is_case_supervisor(request):
        return forbidden(request)

    case = get_object_or_404(BarangayCase, pk=pk)

    if request.method == "POST":
        form = CaseAssignmentForm(request.POST)

        if form.is_valid():
            assigned_user = form.cleaned_data["assigned_to"]

            already_assigned = CaseAssignment.objects.filter(
                case=case,
                assigned_to=assigned_user,
                is_active=True,
            ).exists()

            if already_assigned:
                form.add_error(
                    "assigned_to",
                    "This personnel is already actively assigned to this case.",
                )
            else:
                with transaction.atomic():
                    assignment = form.save(commit=False)
                    assignment.case = case
                    assignment.assigned_by = request.user
                    assignment.is_active = True
                    assignment.save()

                    log(
                        request,
                        "ASSIGN",
                        case,
                        f"Assigned {assigned_user} to case {case.case_number}.",
                    )
                    notify_user(
                        assigned_user,
                        actor=request.user,
                        title=f"Case {case.case_number} assigned to you",
                        message=(
                            f"You were assigned to case {case.case_number}. "
                            f"Case type: {case.case_type}."
                        ),
                        target_url=reverse("case_detail", args=[case.pk]),
                        category="action",
                        related_object=case,
                    )

                messages.success(
                    request,
                    f"{assigned_user} successfully assigned to case {case.case_number}.",
                )

                return redirect("case_detail", pk=case.pk)

    else:
        form = CaseAssignmentForm()

    return render(
        request,
        "core/case_assign.html",
        {
            "form": form,
            "case": case,
        },
    )

@login_required
def case_assignment_deactivate(request, pk):
    if request.method != "POST":
        return forbidden(request)

    if not is_case_supervisor(request):
        return forbidden(request)

    assignment = get_object_or_404(
        CaseAssignment.objects.select_related("case", "assigned_to"),
        pk=pk,
        is_active=True,
    )

    case = assignment.case

    if case.status in ["SETTLED", "CLOSED"]:
        messages.error(
            request,
            "Assignments cannot be deactivated for settled or closed cases.",
        )
        return redirect("case_detail", pk=case.pk)

    with transaction.atomic():
        assignment.is_active = False
        assignment.save(update_fields=["is_active", "updated_at"])

        log(
            request,
            "DEACTIVATE_ASSIGNMENT",
            case,
            (
                f"Deactivated assignment of "
                f"{assignment.assigned_to.get_username()} "
                f"from case {case.case_number}."
            ),
        )
        notify_user(
            assignment.assigned_to,
            actor=request.user,
            title=f"Case {case.case_number} assignment ended",
            message=f"Your active assignment to case {case.case_number} was ended.",
            target_url=reverse("cases"),
            category="update",
            related_object=case,
        )

    messages.success(
        request,
        (
            f"{assignment.assigned_to.get_username()} "
            "has been removed from the active assignment. "
            "The assignment remains in the history."
        ),
    )

    return redirect("case_detail", pk=case.pk)

@login_required
def case_hearing_create(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    case = get_object_or_404(BarangayCase, pk=pk)
    if not can_access_case(request, case):
        return forbidden(request)
    # Do not schedule new sessions for finalized matters.
    if case.status in ["SETTLED", "CLOSED"]:
        messages.warning(
            request,
            "This case is finalized, so a new session cannot be scheduled.",
        )
        return redirect("case_detail", pk=case.pk)
    if request.method == "POST":
        form = CaseHearingForm(request.POST)

        if form.is_valid():
            hearing = form.save(commit=False)
            hearing.case = case
            hearing.created_by = request.user
            hearing.save()
            CaseHearingAttendance.objects.bulk_create([
                CaseHearingAttendance(hearing=hearing, party=party)
                for party in case.parties.all()
            ])

            # Automatically update case status when a hearing is scheduled.
            if case.status == "FILED":
                case.status = "SCHEDULED"
                case.save(update_fields=["status", "updated_at"])

                log(
                    request,
                    "STATUS_UPDATE",
                    case,
                    "Case status automatically changed from FILED to SCHEDULED after hearing scheduling.",
                )

            log(
                request,
                "CREATE",
                case,
                f"Hearing scheduled: {hearing.hearing_type}",
            )
            assigned_users = [
                assignment.assigned_to
                for assignment in CaseAssignment.objects.filter(
                    case=case,
                    is_active=True,
                ).select_related("assigned_to")
            ]
            notify_users(
                assigned_users,
                actor=request.user,
                title=f"Hearing scheduled for case {case.case_number}",
                message=(
                    f"A {hearing.get_hearing_type_display().lower()} session was scheduled "
                    f"for {hearing.scheduled_at:%b %d, %Y at %I:%M %p}."
                ),
                target_url=reverse("case_detail", args=[case.pk]),
                category="update",
                related_object=case,
            )

            messages.success(
                request,
                "Case hearing successfully scheduled.",
            )

            return redirect("case_detail", pk=case.pk)

    else:
        latest_outcome = case.settlements.order_by("-created_at").first()
        latest_hearing = case.hearings.order_by("-scheduled_at").first()
        next_hearing_type = "MEDIATION"
        if (
            latest_outcome and latest_outcome.outcome == "UNSETTLED"
        ) or (
            latest_hearing and latest_hearing.hearing_type == "CONCILIATION"
        ):
            next_hearing_type = "CONCILIATION"
        form = CaseHearingForm(initial={"hearing_type": next_hearing_type})

    return render(
        request,
        "core/case_hearing_form.html",
        {
            "form": form,
            "case": case,
        },
    )

@login_required
def case_hearing_update(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    hearing = get_object_or_404(
        CaseHearing.objects.select_related("case"),
        pk=pk,
    )
    case = hearing.case
    if not can_access_case(request, case):
        return forbidden(request)

    attendance_queryset = hearing.attendance_records.select_related(
        "party"
    ).order_by("party__party_type", "party__full_name")

    if request.method == "POST":
        hearing_form = CaseHearingUpdateForm(request.POST, instance=hearing)
        attendance_formset = CaseHearingAttendanceFormSet(
            request.POST,
            queryset=attendance_queryset,
            prefix="attendance",
        )
        valid = hearing_form.is_valid() and attendance_formset.is_valid()
        if (
            valid
            and hearing_form.cleaned_data["status"] == "COMPLETED"
            and any(
                form.cleaned_data.get("status") == "UNRECORDED"
                for form in attendance_formset.forms
            )
        ):
            hearing_form.add_error(
                None,
                "Record attendance for every listed party before marking the hearing completed.",
            )
            valid = False

        if valid:
            prior_status = hearing.status
            prior_reason = hearing.postponement_reason
            hearing_changed = hearing_form.has_changed()
            attendance_changed = attendance_formset.has_changed()
            with transaction.atomic():
                hearing = hearing_form.save()
                attendance_formset.save()
                if (
                    prior_status != hearing.status
                    or prior_reason != hearing.postponement_reason
                ):
                    log(
                        request,
                        "UPDATE_HEARING_STATUS",
                        case,
                        f"Hearing #{hearing.pk} status changed from "
                        f"{prior_status} to {hearing.status}. "
                        f"Postponement reason: {hearing.postponement_reason or '—'}",
                    )
                if attendance_changed:
                    log(
                        request,
                        "UPDATE_HEARING_ATTENDANCE",
                        case,
                        f"Attendance updated for hearing #{hearing.pk}.",
                    )
                if hearing_changed or attendance_changed:
                    assigned_users = [
                        assignment.assigned_to
                        for assignment in CaseAssignment.objects.filter(
                            case=case,
                            is_active=True,
                        ).select_related("assigned_to")
                    ]
                    notify_users(
                        assigned_users,
                        actor=request.user,
                        title=f"Hearing record updated: {case.case_number}",
                        message=(
                            f"{hearing.get_hearing_type_display()} on "
                            f"{hearing.scheduled_at:%b %d, %Y} is now "
                            f"{hearing.get_status_display().lower()}."
                        ),
                        target_url=reverse("case_detail", args=[case.pk]),
                        category="update",
                        related_object=case,
                    )
            messages.success(request, "Hearing status and attendance were updated.")
            return redirect(f"{reverse('case_detail', args=[case.pk])}#case-hearings")
    else:
        hearing_form = CaseHearingUpdateForm(instance=hearing)
        attendance_formset = CaseHearingAttendanceFormSet(
            queryset=attendance_queryset,
            prefix="attendance",
        )

    return render(
        request,
        "core/case_hearing_update.html",
        {
            "case": case,
            "hearing": hearing,
            "hearing_form": hearing_form,
            "attendance_formset": attendance_formset,
        },
    )


@login_required
def audit_log(request):
    if not can(request,*EXEC):
        return forbidden(request)

    all_items = AuditLog.objects.select_related("actor").all()
    queryset = all_items
    total_count = all_items.count()
    search = request.GET.get("q", "").strip()[:120]
    selected_action = request.GET.get("action", "").strip()[:80]
    selected_record_type = request.GET.get("record_type", "").strip()[:120]
    selected_actor = request.GET.get("actor", "").strip()[:20]
    date_from = request.GET.get("date_from", "").strip()[:10]
    date_to = request.GET.get("date_to", "").strip()[:10]

    if search:
        queryset = queryset.filter(
            Q(action__icontains=search)
            | Q(model_name__icontains=search)
            | Q(object_id__icontains=search)
            | Q(detail__icontains=search)
            | Q(ip_address__icontains=search)
            | Q(actor__username__icontains=search)
            | Q(actor__first_name__icontains=search)
            | Q(actor__last_name__icontains=search)
        )

    action_choices = list(
        all_items.order_by()
        .values_list("action", flat=True)
        .distinct()
        .order_by("action")
    )
    record_type_choices = list(
        all_items.order_by()
        .values_list("model_name", flat=True)
        .distinct()
        .order_by("model_name")
    )
    actor_rows = (
        all_items.exclude(actor__isnull=True)
        .values(
            "actor_id",
            "actor__username",
            "actor__first_name",
            "actor__last_name",
        )
        .distinct()
        .order_by("actor__username")
    )
    actor_choices = [
        {
            "id": row["actor_id"],
            "label": (
                f'{row["actor__first_name"]} {row["actor__last_name"]}'.strip()
                or row["actor__username"]
            ),
        }
        for row in actor_rows
    ]

    if selected_action in action_choices:
        queryset = queryset.filter(action=selected_action)
    else:
        selected_action = ""
    if selected_record_type in record_type_choices:
        queryset = queryset.filter(model_name=selected_record_type)
    else:
        selected_record_type = ""
    actor_ids = {str(choice["id"]) for choice in actor_choices}
    if selected_actor in actor_ids:
        queryset = queryset.filter(actor_id=selected_actor)
    else:
        selected_actor = ""

    for param, lookup in ((date_from, "timestamp__date__gte"), (date_to, "timestamp__date__lte")):
        if param:
            try:
                queryset = queryset.filter(**{lookup: datetime.date.fromisoformat(param)})
            except ValueError:
                if lookup == "timestamp__date__gte":
                    date_from = ""
                else:
                    date_to = ""

    filtered_count = queryset.count()
    page_obj = Paginator(queryset, 50).get_page(request.GET.get("page", 1))
    return render(
        request,
        "core/audit.html",
        {
            "items": page_obj.object_list,
            "page_obj": page_obj,
            "total_count": total_count,
            "filtered_count": filtered_count,
            "search": search,
            "selected_action": selected_action,
            "selected_record_type": selected_record_type,
            "selected_actor": selected_actor,
            "date_from": date_from,
            "date_to": date_to,
            "action_choices": action_choices,
            "record_type_choices": record_type_choices,
            "actor_choices": actor_choices,
        },
    )

@login_required
def households(request):
    if not can(request, *RESIDENT_VIEW):
        return forbidden(request)

    can_write = can(request, *RESIDENT_WRITE)

    # Get available Purok/Sitio values.
    purok_choices = (
        Household.objects
        .exclude(sitio_purok__isnull=True)
        .exclude(sitio_purok__exact="")
        .values_list("sitio_purok", flat=True)
        .distinct()
        .order_by("sitio_purok")
    )

    def add_member_counts(households_on_page):
        for household in households_on_page:
            household.member_count = Resident.objects.filter(
                household_no__iexact=household.household_no
            ).count()

    return render_record_list(
        request,
        title="Households",
        items=Household.objects.all().order_by("household_no"),
        columns=[
            "household_no",
            "head_name",
            "sitio_purok",
            "address",
            "member_count",
        ],
        search_fields=(
            "household_no", "head_name", "sitio_purok", "address"
        ),
        filters=({
            "name": "purok",
            "label": "Purok / Sitio",
            "lookup": "sitio_purok",
            "choices": [(area, area) for area in purok_choices],
        },),
        list_url="households",
        create_url="household_create" if can_write else None,
        edit_url="household_edit" if can_write else None,
        detail_url="household_detail",
        note=(
            "Household registry with the number of residents "
            "assigned to each household."
        ),
        decorate_page=add_member_counts,
    )

@login_required
def household_create(request):
    if not can(request,*RESIDENT_WRITE): return forbidden(request)
    form=HouseholdForm(request.POST or None)
    if request.method=="POST" and form.is_valid(): obj=form.save(commit=False); obj.created_by=request.user; obj.save(); log(request,"CREATE",obj,"Household registered"); return redirect("households")
    return form_page(request,form,"Register household","households")

@login_required
def household_edit(request, pk):
    if not can(request, *RESIDENT_WRITE):
        return forbidden(request)

    obj = get_object_or_404(Household, pk=pk)
    form = HouseholdForm(request.POST or None, instance=obj)

    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log(
            request,
            "UPDATE",
            obj,
            "Household record updated",
        )
        messages.success(request, "Household record updated successfully.")
        return redirect("households")

    return form_page(
        request,
        form,
        "Edit household",
        "households",
    )

@login_required
def household_detail(request, pk):
    if not can(request, *RESIDENT_VIEW):
        return forbidden(request)

    household = get_object_or_404(Household, pk=pk)

    members = Resident.objects.filter(
        household_no__iexact=household.household_no
    ).order_by("last_name", "first_name")

    return render(
        request,
        "core/household_detail.html",
        {
            "household": household,
            "members": members,
            "can_write": can(request, *RESIDENT_WRITE),
        },
    )

@login_required
@require_POST
def household_delete(request, pk):
    if not can(request, *RESIDENT_WRITE):
        return forbidden(request)

    household = get_object_or_404(Household, pk=pk)

    # Do not delete households that still have assigned residents.
    member_count = Resident.objects.filter(
        household_no__iexact=household.household_no
    ).count()

    if member_count > 0:
        messages.error(
            request,
            f"Cannot delete household {household.household_no}: "
            f"{member_count} resident(s) are still assigned to it. "
            "Reassign the residents before deleting this household."
        )
        return redirect("household_detail", pk=household.pk)

    household_number = household.household_no

    # Record the action before deleting the household record.
    log(
        request,
        "DELETE",
        household,
        f"Empty household {household_number} deleted."
    )

    household.delete()

    messages.success(
        request,
        f"Household {household_number} was deleted successfully."
    )
    return redirect("households")

# BHW-only restricted health data
@login_required
def health_profiles(request):
    if not can(request,*HEALTH): return forbidden(request)
    return render_record_list(
        request,
        title="Restricted Health Profiles",
        items=HealthProfile.objects.select_related("resident").order_by("resident__last_name", "resident__first_name"),
        columns=["resident", "blood_type", "nutrition_status", "updated_at"],
        search_fields=("resident__first_name", "resident__last_name"),
        list_url="health_profiles",
        create_url="health_create",
        health_nav=True,
    )

@login_required
def health_create(request):
    if not can(request,*HEALTH): return forbidden(request)
    form=HealthProfileForm(request.POST or None)
    if request.method=="POST" and form.is_valid(): obj=form.save(commit=False); obj.updated_by=request.user; obj.save(); log(request,"CREATE",obj,"Restricted health profile created"); return redirect("health_profiles")
    return form_page(request,form,"Create restricted health profile","health_profiles")


@login_required
def child_health_records(request):
    if not can(request, *HEALTH, *RESIDENT_VIEW):
        return forbidden(request)
    can_manage_health_registry = can(request, *HEALTH)
    can_create_resident_from_child = can(request, *RESIDENT_WRITE)
    can_manage_guardian_links = can(request, *RESIDENT_WRITE)
    return render_record_list(
        request,
        title="Child Registry",
        note=(
            "New Resident records created from a child profile remain pending "
            "until the normal resident verification is completed."
        ),
        items=ChildHealthRecord.objects.select_related("resident"),
        columns=[
            "child_code",
            "child_name",
            "birth_date",
            "parent_guardian_name",
            "sitio_purok",
            "registry_status",
        ],
        search_fields=(
            "first_name",
            "middle_name",
            "last_name",
            "parent_guardian_name",
            "household_no",
        ),
        list_url="child_health_records",
        create_url="child_health_create" if can_manage_health_registry else None,
        create_label="Register Child / Newborn",
        edit_url="child_health_edit" if can_manage_health_registry else None,
        row_immunization_url=(
            "child_immunization_create" if can_manage_health_registry else None
        ),
        child_link_url=(
            "child_health_link"
            if can_manage_health_registry or can_create_resident_from_child
            else None
        ),
        row_create_resident_url=(
            "child_health_create_resident" if can_create_resident_from_child else None
        ),
        row_guardian_link_url=(
            "child_guardian_links" if can_manage_guardian_links else None
        ),
        health_nav=can_manage_health_registry,
    )


@login_required
def child_guardian_links(request, pk):
    if not can(request, *RESIDENT_WRITE):
        return forbidden(request)

    child = get_object_or_404(ChildHealthRecord, pk=pk)
    form = ChildGuardianLinkForm(request.POST or None, child=child)
    if request.method == "POST" and form.is_valid():
        application = form.cleaned_data["account_application"]
        # Recheck eligibility at save time so a recently disabled account or
        # resident cannot be granted access from a stale form.
        eligible_application = ResidentAccountApplication.objects.filter(
            pk=application.pk,
            status=ResidentAccountApplication.STATUS_APPROVED,
            resident__status="ACTIVE",
            user__is_active=True,
        ).first()
        if not eligible_application:
            form.add_error(
                "account_application",
                "This account is no longer eligible. Refresh and select an active, verified account.",
            )
        else:
            existing_active = ChildGuardianLink.objects.filter(
                child=child,
                account_application=eligible_application,
                is_active=True,
            ).first()
            if existing_active:
                messages.info(
                    request,
                    "This account already has active access to this child’s immunization history.",
                )
                return redirect("child_guardian_links", pk=child.pk)

            # Create a fresh row on re-link so previous revocation details
            # remain intact in the access history.
            try:
                with transaction.atomic():
                    link = ChildGuardianLink.objects.create(
                        child=child,
                        account_application=eligible_application,
                        relationship=form.cleaned_data["relationship"],
                        verification_note=form.cleaned_data["verification_note"],
                        linked_by=request.user,
                        linked_at=timezone.now(),
                    )
            except IntegrityError:
                messages.info(
                    request,
                    "This account already has active access to this child’s immunization history.",
                )
                return redirect("child_guardian_links", pk=child.pk)

            log(
                request,
                "CREATE",
                link,
                f"Verified {link.get_relationship_display().lower()} access to child immunization history for account {eligible_application.user.get_username()}.",
            )
            notify_user(
                eligible_application.user,
                actor=request.user,
                title="Child immunization records are available",
                message=(
                    f"The barangay verified your relationship to {child.child_name}. "
                    "You can now view this child’s immunization history in your resident portal."
                ),
                target_url=reverse("my_children_immunizations"),
                category="decision",
                related_object=link,
            )
            messages.success(
                request,
                f"Verified account access for {eligible_application.user.get_username()}.",
            )
            return redirect("child_guardian_links", pk=child.pk)

    links = (
        ChildGuardianLink.objects.filter(child=child)
        .select_related("account_application__resident", "account_application__user", "linked_by", "revoked_by")
        .order_by("-is_active", "-linked_at", "-pk")
    )
    return render(
        request,
        "core/child_guardian_links.html",
        {"child": child, "form": form, "guardian_links": links},
    )


@login_required
@require_POST
@transaction.atomic
def child_guardian_revoke(request, pk, link_pk):
    if not can(request, *RESIDENT_WRITE):
        return forbidden(request)

    child = get_object_or_404(ChildHealthRecord, pk=pk)
    link = get_object_or_404(
        ChildGuardianLink.objects.select_for_update().select_related(
            "account_application__user"
        ),
        pk=link_pk,
        child=child,
        is_active=True,
    )
    reason = request.POST.get("reason", "").strip()
    if not reason:
        messages.error(request, "Enter a reason before removing this guardian’s access.")
        return redirect("child_guardian_links", pk=child.pk)

    link.is_active = False
    link.revoked_by = request.user
    link.revoked_at = timezone.now()
    link.revocation_reason = reason[:500]
    link.save(
        update_fields=[
            "is_active",
            "revoked_by",
            "revoked_at",
            "revocation_reason",
            "updated_at",
        ]
    )
    log(
        request,
        "REVOKE",
        link,
        f"Guardian access for {link.account_application.user.get_username()} revoked: {link.revocation_reason}",
    )
    notify_user(
        link.account_application.user,
        actor=request.user,
        title="Child immunization access was removed",
        message=f"Your access to {child.child_name}’s immunization history was removed by barangay staff.",
        target_url=reverse("dashboard"),
        category="update",
        related_object=link,
    )
    messages.success(request, "Guardian access was removed and recorded in the audit trail.")
    return redirect("child_guardian_links", pk=child.pk)


@login_required
def my_children_immunizations(request):
    application = (
        ResidentAccountApplication.objects.filter(
            user=request.user,
            status=ResidentAccountApplication.STATUS_APPROVED,
            resident__status="ACTIVE",
        )
        .select_related("resident")
        .first()
    )
    if not application:
        return render(
            request,
            "core/my_children_immunizations.html",
            {"portal_verified": False, "children": []},
        )

    links = list(
        ChildGuardianLink.objects.filter(
            account_application=application,
            is_active=True,
        )
        .select_related("child")
        .prefetch_related(
            Prefetch(
                "child__immunization_records",
                queryset=ChildImmunizationRecord.objects.order_by(
                    "-administered_date", "-pk"
                ),
                to_attr="portal_immunizations",
            )
        )
        .order_by("child__last_name", "child__first_name", "child__birth_date")
    )
    today = timezone.localdate()
    due_window_end = today + timedelta(days=30)
    for link in links:
        for record in link.child.portal_immunizations:
            if not record.next_due_date:
                record.portal_due_status = "Not scheduled"
            elif record.next_due_date < today:
                record.portal_due_status = "Overdue"
            elif record.next_due_date <= due_window_end:
                record.portal_due_status = "Due soon"
            else:
                record.portal_due_status = "Scheduled"

    return render(
        request,
        "core/my_children_immunizations.html",
        {
            "portal_verified": True,
            "guardian_resident": application.resident,
            "children": links,
        },
    )


@login_required
def child_health_create(request):
    if not can(request, *HEALTH):
        return forbidden(request)
    form = ChildHealthRecordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        child = form.save(commit=False)
        child.created_by = request.user
        child.save()
        log(request, "CREATE", child, "Provisional BHW child record created")
        notify_roles(
            SECRETARY,
            actor=request.user,
            title="Child record may need resident linking",
            message=(
                f"{child.child_name} was added to the BHW child registry. "
                "Review whether a matching resident record should be linked or created."
            ),
            target_url=reverse("child_health_records"),
            category="action",
            related_object=child,
        )
        messages.success(
            request,
            f"{child.child_name} was added to the BHW child registry.",
        )
        return redirect("child_health_records")
    return form_page(
        request,
        form,
        "Register Child / Newborn",
        "child_health_records",
    )


@login_required
def child_health_edit(request, pk):
    if not can(request, *HEALTH):
        return forbidden(request)
    child = get_object_or_404(ChildHealthRecord, pk=pk)
    form = ChildHealthRecordForm(request.POST or None, instance=child)
    if request.method == "POST" and form.is_valid():
        child = form.save()
        log(request, "UPDATE", child, "BHW child registry record updated")
        messages.success(request, "Child registry record updated.")
        return redirect("child_health_records")
    return form_page(
        request,
        form,
        "Edit Child Registry Record",
        "child_health_records",
    )


@login_required
def child_health_link(request, pk):
    if not can(request, *HEALTH, *RESIDENT_WRITE):
        return forbidden(request)
    child = get_object_or_404(ChildHealthRecord, pk=pk)
    if child.resident_id:
        messages.info(request, "This child is already linked to a resident record.")
        return redirect("child_health_records")

    form = ChildHealthRecordLinkForm(
        request.POST or None,
        child=child,
    )
    if request.method == "POST" and form.is_valid():
        resident = form.cleaned_data["resident"]
        child.resident = resident
        child.first_name = resident.first_name
        child.middle_name = resident.middle_name
        child.last_name = resident.last_name
        child.sex = resident.sex or child.sex
        child.household_no = resident.household_no or child.household_no
        child.sitio_purok = resident.sitio_purok or child.sitio_purok
        child.save()
        ChildImmunizationRecord.objects.filter(child_profile=child).update(
            resident=resident
        )
        log(
            request,
            "UPDATE",
            child,
            f"BHW child record linked to resident #{resident.pk}",
        )
        notify_users(
            [child.created_by, resident.created_by],
            actor=request.user,
            title="Child profile linked to resident",
            message=(
                f"{child.child_name} was linked to resident record #{resident.pk}. "
                "The child and resident records now share the same profile."
            ),
            target_url=reverse("child_health_records"),
            category="decision",
            related_object=child,
        )
        messages.success(request, "Child profile linked to the active resident record.")
        return redirect("child_health_records")

    return form_page(
        request,
        form,
        f"Link {child.child_name} to Resident Registry",
        "child_health_records",
    )


@login_required
@require_POST
@transaction.atomic
def child_health_create_resident(request, pk):
    if not can(request, *RESIDENT_WRITE):
        return forbidden(request)

    child = get_object_or_404(
        ChildHealthRecord.objects.select_for_update(),
        pk=pk,
    )
    if child.resident_id:
        messages.info(request, "This child is already linked to a resident record.")
        return redirect("child_health_records")

    if not child.first_name or not child.last_name:
        messages.error(
            request,
            "Add the child's first and last name before creating a Resident record.",
        )
        return redirect("child_health_records")

    possible_duplicates = Resident.objects.filter(
        first_name__iexact=child.first_name.strip(),
        last_name__iexact=child.last_name.strip(),
        birth_date=child.birth_date,
    ).exclude(status="ARCHIVED")
    if possible_duplicates.exists():
        linkable_duplicate = possible_duplicates.filter(
            status__in=["ACTIVE", "PENDING"],
            child_health_record__isnull=True,
        ).exists()
        if linkable_duplicate:
            duplicate_message = (
                "A Resident with the same name and birth date already exists. "
                "Use Link Resident to avoid creating a duplicate."
            )
        elif possible_duplicates.filter(status="INACTIVE").exists():
            duplicate_message = (
                "A matching inactive Resident exists. Reactivate that record "
                "before linking this child."
            )
        else:
            duplicate_message = (
                "A matching Resident is already linked to another child profile. "
                "Review the Child Registry for a duplicate profile."
            )
        messages.error(
            request,
            duplicate_message,
        )
        return redirect("child_health_records")

    resident = Resident.objects.create(
        first_name=child.first_name.strip(),
        middle_name=child.middle_name.strip(),
        last_name=child.last_name.strip(),
        birth_date=child.birth_date,
        sex=child.sex,
        household_no=child.household_no,
        sitio_purok=child.sitio_purok,
        status="PENDING",
        created_by=request.user,
        notes=f"Created from BHW child profile {child.child_code}.",
    )
    child.resident = resident
    child.save(update_fields=["resident", "updated_at"])
    ChildImmunizationRecord.objects.filter(child_profile=child).update(
        resident=resident
    )
    log(
        request,
        "CREATE",
        resident,
        f"Pending Resident record created from BHW child profile {child.child_code}",
    )
    log(
        request,
        "UPDATE",
        child,
        f"Linked to pending Resident record #{resident.pk}",
    )
    notify_roles(
        SECRETARY,
        actor=request.user,
        title="Child resident record needs verification",
        message=(
            f"Pending resident #{resident.pk} was created for {child.child_name}. "
            "Verify the resident record before activation."
        ),
        target_url=reverse("residents"),
        category="action",
        related_object=resident,
    )
    notify_roles(
        HEALTH,
        actor=request.user,
        title="Child linked to a pending resident record",
        message=(
            f"{child.child_name} is linked to pending resident #{resident.pk}. "
            "A Secretary must finish resident verification."
        ),
        target_url=reverse("child_health_records"),
        category="update",
        related_object=child,
    )
    notify_user(
        child.created_by,
        actor=request.user,
        title="Child resident record is awaiting verification",
        message=(
            f"A pending resident record #{resident.pk} was created for "
            f"{child.child_name}. Secretary verification is still required."
        ),
        target_url=reverse("child_health_records"),
        category="update",
        related_object=child,
    )
    messages.success(
        request,
        "Pending Resident record created and linked. Complete resident verification "
        "before activating the record.",
    )
    return redirect("child_health_records")


@login_required
def child_immunization_records(request):
    if not can(request, *HEALTH):
        return forbidden(request)
    today = timezone.localdate()
    due_window_end = today + timedelta(days=30)
    due_filter = request.GET.get("due", "").strip()
    items = ChildImmunizationRecord.objects.select_related(
        "child_profile", "child_profile__resident", "recorded_by"
    )
    immunizations_with_due_date = items.filter(next_due_date__isnull=False)
    overdue_count = immunizations_with_due_date.filter(
        next_due_date__lt=today
    ).count()
    upcoming_count = immunizations_with_due_date.filter(
        next_due_date__gte=today,
        next_due_date__lte=due_window_end,
    ).count()

    if due_filter == "overdue":
        items = items.filter(next_due_date__lt=today).order_by(
            "next_due_date", "child_profile__last_name", "child_profile__first_name"
        )
    elif due_filter == "upcoming":
        items = items.filter(
            next_due_date__gte=today,
            next_due_date__lte=due_window_end,
        ).order_by(
            "next_due_date", "child_profile__last_name", "child_profile__first_name"
        )
    elif due_filter not in ("", "all"):
        due_filter = ""

    def label_due_status(records):
        for record in records:
            if not record.next_due_date:
                record.due_status = "Not scheduled"
            elif record.next_due_date < today:
                record.due_status = "Overdue"
            elif record.next_due_date <= due_window_end:
                record.due_status = "Due soon"
            else:
                record.due_status = "Scheduled"

    return render_record_list(
        request,
        title="Child Immunization Records",
        items=items,
        columns=[
            "child_profile",
            "vaccine_name",
            "dose",
            "administered_date",
            "next_due_date",
            "due_status",
        ],
        search_fields=(
            "child_profile__first_name",
            "child_profile__last_name",
            "child_profile__parent_guardian_name",
            "vaccine_name",
        ),
        list_url="child_immunization_records",
        create_url="child_immunization_create",
        edit_url="child_immunization_edit",
        print_url="child_immunization_worklist_print",
        row_print_url="child_immunization_history_print",
        child_health_records_url="child_health_records",
        health_nav=True,
        decorate_page=label_due_status,
        immunization_worklist=True,
        due_filter=due_filter,
        overdue_count=overdue_count,
        upcoming_count=upcoming_count,
    )


@login_required
def child_immunization_create(request):
    if not can(request, *HEALTH):
        return forbidden(request)
    initial = {}
    selected_child = request.GET.get("child_profile", "")
    if selected_child.isdigit():
        initial["child_profile"] = selected_child
    form = ChildImmunizationRecordForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        record = form.save(commit=False)
        record.recorded_by = request.user
        record.resident = record.child_profile.resident
        record.save()
        log(request, "CREATE", record, "Child immunization record added")
        messages.success(request, "Child immunization record added.")
        return redirect("child_immunization_records")
    return form_page(
        request,
        form,
        "Add Child Immunization Record",
        "child_immunization_records",
    )


@login_required
def child_immunization_edit(request, pk):
    if not can(request, *HEALTH):
        return forbidden(request)
    record = get_object_or_404(ChildImmunizationRecord, pk=pk)
    form = ChildImmunizationRecordForm(request.POST or None, instance=record)
    if request.method == "POST" and form.is_valid():
        updated_record = form.save()
        if updated_record.resident_id != updated_record.child_profile.resident_id:
            updated_record.resident = updated_record.child_profile.resident
            updated_record.save(update_fields=["resident", "updated_at"])
        log(request, "UPDATE", updated_record, "Child immunization record updated")
        messages.success(request, "Child immunization record updated.")
        return redirect("child_immunization_records")
    return form_page(
        request,
        form,
        "Edit Child Immunization Record",
        "child_immunization_records",
    )


@login_required
def child_immunization_worklist_print(request):
    if not can(request, *HEALTH):
        return forbidden(request)

    today = timezone.localdate()
    due_window_end = today + timedelta(days=30)
    due_filter = request.GET.get("due", "").strip()
    query = request.GET.get("q", "").strip()[:120]
    records = ChildImmunizationRecord.objects.select_related(
        "child_profile", "child_profile__resident", "recorded_by"
    )

    if due_filter == "overdue":
        records = records.filter(next_due_date__lt=today).order_by(
            "next_due_date", "child_profile__last_name", "child_profile__first_name"
        )
        due_label = "Overdue"
    elif due_filter == "upcoming":
        records = records.filter(
            next_due_date__gte=today,
            next_due_date__lte=due_window_end,
        ).order_by(
            "next_due_date", "child_profile__last_name", "child_profile__first_name"
        )
        due_label = "Due in the next 30 days"
    else:
        due_filter = ""
        due_label = "All records"

    if query:
        records = records.filter(
            Q(child_profile__first_name__icontains=query)
            | Q(child_profile__last_name__icontains=query)
            | Q(child_profile__parent_guardian_name__icontains=query)
            | Q(vaccine_name__icontains=query)
        )

    for record in records:
        if not record.next_due_date:
            record.due_status = "Not scheduled"
        elif record.next_due_date < today:
            record.due_status = "Overdue"
        elif record.next_due_date <= due_window_end:
            record.due_status = "Due soon"
        else:
            record.due_status = "Scheduled"

    return render(
        request,
        "core/child_immunization_print.html",
        {
            "items": records,
            "child": None,
            "report_title": "Child Immunization Worklist",
            "due_label": due_label,
            "printed_at": timezone.localtime(),
            "barangay_settings": BarangaySettings.objects.filter(pk=1).first(),
        },
    )


@login_required
def child_immunization_history_print(request, child_pk):
    if not can(request, *HEALTH):
        return forbidden(request)

    child = get_object_or_404(ChildHealthRecord, pk=child_pk)
    today = timezone.localdate()
    due_window_end = today + timedelta(days=30)
    records = list(
        ChildImmunizationRecord.objects.filter(child_profile=child)
        .select_related("child_profile", "child_profile__resident", "recorded_by")
        .order_by("administered_date", "pk")
    )
    for record in records:
        if not record.next_due_date:
            record.due_status = "Not scheduled"
        elif record.next_due_date < today:
            record.due_status = "Overdue"
        elif record.next_due_date <= due_window_end:
            record.due_status = "Due soon"
        else:
            record.due_status = "Scheduled"

    return render(
        request,
        "core/child_immunization_print.html",
        {
            "items": records,
            "child": child,
            "report_title": "Child Immunization Record",
            "due_label": "Complete immunization history",
            "printed_at": timezone.localtime(),
            "barangay_settings": BarangaySettings.objects.filter(pk=1).first(),
        },
    )

# Barangay property and asset register
def _asset_queryset_for_request(request):
    items = AssetInventory.objects.all().order_by("asset_code", "pk")
    search = request.GET.get("q", "").strip()[:120]
    status = request.GET.get("status", "").strip()
    category = request.GET.get("category", "").strip()[:100]
    location = request.GET.get("location", "").strip()[:200]

    if search:
        items = items.filter(
            Q(asset_code__icontains=search)
            | Q(name__icontains=search)
            | Q(category__icontains=search)
            | Q(location__icontains=search)
            | Q(custodian__icontains=search)
            | Q(serial_number__icontains=search)
        )
    valid_statuses = {value for value, _label in AssetInventory.STATUS}
    if status not in valid_statuses:
        status = ""
    if status:
        items = items.filter(status=status)
    categories = list(
        AssetInventory.objects.exclude(category="")
        .values_list("category", flat=True).distinct().order_by("category")
    )
    if category not in categories:
        category = ""
    if category:
        items = items.filter(category=category)
    locations = list(
        AssetInventory.objects.exclude(location="")
        .values_list("location", flat=True).distinct().order_by("location")
    )
    if location not in locations:
        location = ""
    if location:
        items = items.filter(location=location)
    return items, {
        "q": search,
        "status": status,
        "category": category,
        "location": location,
        "categories": categories,
        "locations": locations,
    }


@login_required
def assets(request):
    if not can(request, *ASSET_VIEW):
        return forbidden(request)
    items, filters = _asset_queryset_for_request(request)
    total_value = sum(
        (item.recorded_value for item in AssetInventory.objects.exclude(status="DISPOSED").only("quantity", "unit_value")),
        Decimal("0.00"),
    )
    page_obj = Paginator(items, 25).get_page(request.GET.get("page", 1))
    return render(request, "core/assets.html", {
        **filters,
        "status_choices": AssetInventory.STATUS,
        "items": page_obj.object_list,
        "page_obj": page_obj,
        "result_count": page_obj.paginator.count,
        "total_assets": AssetInventory.objects.exclude(status="DISPOSED").count(),
        "total_units": AssetInventory.objects.exclude(status="DISPOSED").aggregate(total=Sum("quantity"))["total"] or 0,
        "in_use_count": AssetInventory.objects.filter(status="IN_USE").count(),
        "repair_count": AssetInventory.objects.filter(status="REPAIR").count(),
        "recorded_value": total_value,
        "can_manage_assets": can(request, *ASSETS),
    })


@login_required
def asset_create(request):
    if not can(request, *ASSETS):
        return forbidden(request)
    form = AssetForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        asset = form.save(commit=False)
        asset.created_by = request.user
        asset.save()
        log(request, "CREATE", asset, "Asset inventory item created")
        messages.success(request, f"Asset {asset.asset_code} was added to the register.")
        return redirect("asset_detail", pk=asset.pk)
    return render(request, "core/asset_form.html", {"form": form, "asset": None})


@login_required
def asset_edit(request, pk):
    if not can(request, *ASSETS):
        return forbidden(request)
    asset = get_object_or_404(AssetInventory, pk=pk)
    form = AssetForm(request.POST or None, instance=asset)
    if request.method == "POST" and form.is_valid():
        changed_labels = [
            form.fields[name].label
            for name, value in form.cleaned_data.items()
            if getattr(asset, name, None) != value
        ]
        asset = form.save()
        detail = "Asset inventory details updated"
        if changed_labels:
            detail += "; updated fields: " + ", ".join(changed_labels)
        log(request, "UPDATE", asset, detail)
        messages.success(request, f"Asset {asset.asset_code} was updated.")
        return redirect("asset_detail", pk=asset.pk)
    return render(request, "core/asset_form.html", {"form": form, "asset": asset})


@login_required
def asset_detail(request, pk):
    if not can(request, *ASSET_VIEW):
        return forbidden(request)
    asset = get_object_or_404(AssetInventory, pk=pk)
    activity_form = AssetActivityForm()
    verification_url = request.build_absolute_uri(reverse("asset_detail", args=[asset.pk]))
    return render(request, "core/asset_detail.html", {
        "asset": asset,
        "activities": asset.activities.select_related("recorded_by")[:50],
        "recent_counts": asset.count_entries.select_related("count").order_by("-count__count_date")[:5],
        "activity_form": activity_form,
        "asset_qr": _qr_code_data_uri(verification_url),
        "can_manage_assets": can(request, *ASSETS),
    })


@login_required
@require_POST
def asset_activity_create(request, pk):
    if not can(request, *ASSETS):
        return forbidden(request)
    asset = get_object_or_404(AssetInventory, pk=pk)
    if asset.status == "DISPOSED":
        messages.error(request, "A disposed asset is read-only. Contact the system administrator if its record needs correction.")
        return redirect("asset_detail", pk=asset.pk)
    form = AssetActivityForm(request.POST)
    if not form.is_valid():
        for error in form.non_field_errors():
            messages.error(request, error)
        for field, errors in form.errors.items():
            if field != "__all__":
                for error in errors:
                    messages.error(request, error)
        return redirect("asset_detail", pk=asset.pk)

    activity = form.save(commit=False)
    if activity.event_type == "REPAIR_COMPLETE" and asset.status != "REPAIR":
        messages.error(request, "This asset is not marked as under repair.")
        return redirect("asset_detail", pk=asset.pk)

    with transaction.atomic():
        activity.asset = asset
        activity.recorded_by = request.user
        activity.previous_location = asset.location
        activity.previous_custodian = asset.custodian
        activity.previous_status = asset.status
        activity.previous_quantity = asset.quantity

        if activity.event_type == "TRANSFER":
            if form.cleaned_data.get("clear_location"):
                asset.location = ""
            elif activity.new_location:
                asset.location = activity.new_location
            if form.cleaned_data.get("clear_custodian"):
                asset.custodian = ""
            elif activity.new_custodian:
                asset.custodian = activity.new_custodian
            if activity.new_custodian or form.cleaned_data.get("clear_custodian"):
                if asset.custodian:
                    asset.status = "IN_USE"
                elif asset.status == "IN_USE":
                    asset.status = "AVAILABLE"
        elif activity.event_type == "REPAIR":
            asset.status = "REPAIR"
        elif activity.event_type == "REPAIR_COMPLETE":
            asset.status = "IN_USE" if asset.custodian else "AVAILABLE"
        elif activity.event_type == "CONDITION":
            asset.condition = activity.condition
        elif activity.event_type == "QUANTITY":
            asset.quantity = activity.new_quantity
        elif activity.event_type == "DISPOSE":
            asset.status = "DISPOSED"
            asset.disposed_date = timezone.localdate()

        activity.new_location = asset.location
        activity.new_custodian = asset.custodian
        activity.new_status = asset.status
        activity.new_quantity = asset.quantity
        asset.save()
        activity.save()

    log(request, "UPDATE", asset, f"Asset activity recorded: {activity.get_event_type_display()}")
    messages.success(request, f"{activity.get_event_type_display()} recorded for {asset.asset_code}.")
    return redirect("asset_detail", pk=asset.pk)


@login_required
def asset_label(request, pk):
    if not can(request, *ASSET_VIEW):
        return forbidden(request)
    asset = get_object_or_404(AssetInventory, pk=pk)
    return render(request, "core/asset_label.html", {
        "asset": asset,
        "barangay_settings": BarangaySettings.objects.filter(pk=1).first(),
        "asset_qr": _qr_code_data_uri(request.build_absolute_uri(reverse("asset_detail", args=[asset.pk]))),
    })


@login_required
def asset_inventory_print(request):
    if not can(request, *ASSET_VIEW):
        return forbidden(request)
    items, filters = _asset_queryset_for_request(request)
    return render(request, "core/asset_inventory_print.html", {
        "items": items,
        "filters": filters,
        "barangay_settings": BarangaySettings.objects.filter(pk=1).first(),
        "printed_at": timezone.localtime(),
    })


@login_required
def asset_inventory_export(request):
    if not can(request, *ASSET_VIEW):
        return forbidden(request)
    items, _filters = _asset_queryset_for_request(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="barangay-asset-register.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["Asset Code", "Asset Name", "Category", "Serial Number", "Quantity", "Unit Value", "Recorded Total", "Status", "Condition", "Location", "Custodian", "Acquisition Date", "Funding Source", "Supplier", "Purchase Reference", "Warranty Expiry"])
    def safe_csv_value(value):
        if isinstance(value, str) and value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
            return "'" + value
        return value
    for asset in items.iterator():
        writer.writerow([safe_csv_value(value) for value in [
            asset.asset_code, asset.name, asset.category, asset.serial_number,
            asset.quantity, asset.unit_value, asset.recorded_value,
            asset.get_status_display(), asset.get_condition_display(), asset.location,
            asset.custodian, asset.acquired_date or "", asset.funding_source,
            asset.supplier, asset.purchase_reference, asset.warranty_expiry or "",
        ]])
    return response


@login_required
def asset_count_list(request):
    if not can(request, *ASSET_VIEW):
        return forbidden(request)
    counts = AssetInventoryCount.objects.select_related("prepared_by").all()
    page_obj = Paginator(counts, 20).get_page(request.GET.get("page", 1))
    for count in page_obj.object_list:
        count_items = list(count.items.all())
        count.asset_total = len(count_items)
        count.checked_total = sum(item.is_verified for item in count_items)
        count.discrepancy_count = sum(item.has_discrepancy for item in count_items)
    return render(request, "core/asset_count_list.html", {
        "counts": page_obj.object_list,
        "page_obj": page_obj,
        "can_manage_assets": can(request, *ASSETS),
    })


@login_required
def asset_count_create(request):
    if not can(request, *ASSETS):
        return forbidden(request)
    initial = {
        "title": f"Annual Physical Count — {timezone.localdate().year}",
        "count_date": timezone.localdate(),
    }
    form = AssetInventoryCountForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        register = AssetInventory.objects.exclude(status="DISPOSED").order_by("asset_code")
        if not register.exists():
            messages.error(request, "Add assets to the register before starting a physical count.")
        else:
            with transaction.atomic():
                count = form.save(commit=False)
                count.prepared_by = request.user
                count.save()
                AssetInventoryCountItem.objects.bulk_create([
                    AssetInventoryCountItem(
                        count=count,
                        asset=asset,
                        asset_code_snapshot=asset.asset_code,
                        asset_name_snapshot=asset.name,
                        category_snapshot=asset.category,
                        serial_number_snapshot=asset.serial_number,
                        expected_quantity=asset.quantity,
                        expected_location=asset.location,
                        expected_condition=asset.condition,
                    )
                    for asset in register
                ])
            log(request, "CREATE", count, f"Physical asset count started with {count.items.count()} assets")
            messages.success(request, "Physical count started. Record the quantity and condition found for each asset.")
            return redirect("asset_count_detail", pk=count.pk)
    return render(request, "core/asset_count_form.html", {"form": form})


@login_required
def asset_count_detail(request, pk):
    if not can(request, *ASSET_VIEW):
        return forbidden(request)
    can_manage_assets = can(request, *ASSETS)
    if request.method == "POST" and not can_manage_assets:
        return forbidden(request)
    count = get_object_or_404(AssetInventoryCount.objects.select_related("prepared_by"), pk=pk)
    queryset = count.items.select_related("asset").order_by("asset__asset_code")
    formset = AssetInventoryCountItemFormSet(
        request.POST or None,
        queryset=queryset,
        prefix="items",
    )
    if request.method == "POST":
        if count.status == "COMPLETED":
            messages.error(request, "Completed physical counts are locked.")
            return redirect("asset_count_detail", pk=count.pk)
        if formset.is_valid():
            with transaction.atomic():
                previous_unregistered_assets = count.unrecorded_assets
                for item_form in formset.forms:
                    if not item_form.has_changed():
                        continue
                    item = item_form.save(commit=False)
                    if item.counted_quantity is not None:
                        item.checked_at = timezone.now()
                        item.checked_by = request.user
                    else:
                        item.checked_at = None
                        item.checked_by = None
                    item.save()
                    log(
                        request,
                        "UPDATE",
                        item,
                        f"Physical count {count.title}: quantity {item_form.initial.get('counted_quantity') or 'not entered'} to {item.counted_quantity if item.counted_quantity is not None else 'not entered'}; location found {item.found_location or 'not entered'}.",
                    )
                count.unrecorded_assets = request.POST.get("unrecorded_assets", "")[:10000]
                count.save(update_fields=["unrecorded_assets", "updated_at"])
                if count.unrecorded_assets != previous_unregistered_assets:
                    log(request, "UPDATE", count, "Physical count notes for unregistered items updated")
            messages.success(request, "Physical count entries saved.")
            return redirect("asset_count_detail", pk=count.pk)
    count_items = list(queryset)
    rows = list(zip(formset.forms, count_items))
    completed_items = sum(item.is_verified for item in count_items)
    discrepancies = sum(item.has_discrepancy for item in count_items)
    return render(request, "core/asset_count_detail.html", {
        "count": count,
        "formset": formset,
        "unrecorded_assets_value": request.POST.get("unrecorded_assets", count.unrecorded_assets) if request.method == "POST" else count.unrecorded_assets,
        "count_items": count_items,
        "rows": rows,
        "completed_items": completed_items,
        "discrepancy_count": discrepancies,
        "missing_count": len(count_items) - completed_items,
        "can_complete": bool(count_items) and completed_items == len(count_items) and count.status == "DRAFT",
        "can_manage_assets": can_manage_assets,
    })


@login_required
@require_POST
def asset_count_complete(request, pk):
    if not can(request, *ASSETS):
        return forbidden(request)
    count = get_object_or_404(AssetInventoryCount, pk=pk)
    if count.status == "COMPLETED":
        messages.info(request, "This physical count is already completed.")
        return redirect("asset_count_detail", pk=count.pk)
    incomplete = sum(not item.is_verified for item in count.items.all())
    if incomplete:
        messages.error(request, f"Complete the quantity, found location and condition, or a not-found explanation for every asset ({incomplete} remaining).")
        return redirect("asset_count_detail", pk=count.pk)
    count.status = "COMPLETED"
    count.save(update_fields=["status", "updated_at"])
    log(request, "UPDATE", count, "Physical asset count completed")
    messages.success(request, "Physical count completed and locked. You can print the count report.")
    return redirect("asset_count_detail", pk=count.pk)


@login_required
def asset_count_print(request, pk):
    if not can(request, *ASSET_VIEW):
        return forbidden(request)
    count = get_object_or_404(AssetInventoryCount.objects.select_related("prepared_by"), pk=pk)
    items = list(count.items.select_related("asset", "checked_by").order_by("asset__asset_code"))
    return render(request, "core/asset_count_print.html", {
        "count": count,
        "items": items,
        "barangay_settings": BarangaySettings.objects.filter(pk=1).first(),
        "printed_at": timezone.localtime(),
        "discrepancy_count": sum(item.has_discrepancy for item in items),
        "missing_count": sum(not item.is_verified for item in items),
    })

# Announcements and public resident portal

def notify_due_urgent_announcement_residents():
    """Notify linked, verified resident accounts when urgent notices go live."""
    now = timezone.now()
    due_ids = list(
        Announcement.objects.filter(
            workflow_status="APPROVED",
            published=True,
            priority="URGENT",
            residents_notified_at__isnull=True,
        ).filter(
            Q(publish_from__isnull=True) | Q(publish_from__lte=now)
        ).filter(
            Q(publish_until__isnull=True) | Q(publish_until__gte=now)
        ).order_by("pk").values_list("pk", flat=True)[:100]
    )
    if not due_ids:
        return 0

    resident_users = list(
        ResidentAccountApplication.objects.filter(
            status=ResidentAccountApplication.STATUS_APPROVED,
            resident__isnull=False,
            resident__status="ACTIVE",
        ).values_list("user", flat=True)
    )
    if not resident_users:
        return 0

    User = get_user_model()
    recipients = list(User.objects.filter(pk__in=resident_users, is_active=True))
    sent_count = 0
    for announcement_id in due_ids:
        with transaction.atomic():
            announcement = (
                Announcement.objects.select_for_update()
                .filter(pk=announcement_id, residents_notified_at__isnull=True)
                .first()
            )
            if announcement is None:
                continue
            sent = notify_users(
                recipients,
                title=f"Urgent barangay notice: {announcement.title}",
                message=(
                    f"A new urgent {announcement.get_category_display().lower()} "
                    "announcement is available on the public portal."
                ),
                target_url=f"{reverse('public_portal')}#announcements",
                category="update",
                related_object=announcement,
            )
            if sent:
                announcement.residents_notified_at = now
                announcement.save(update_fields=["residents_notified_at", "updated_at"])
                sent_count += sent
    return sent_count


def public_portal(request):
    notify_due_urgent_announcement_residents()
    now = timezone.now()
    category = request.GET.get("category", "").strip()
    valid_categories = {value for value, _ in Announcement.CATEGORY_CHOICES}
    if category not in valid_categories:
        category = ""

    language = request.GET.get("lang", "en").strip().lower()
    if language not in {"en", "bisaya"}:
        language = "en"

    qs = Announcement.objects.filter(
        workflow_status="APPROVED",
        published=True,
    ).filter(
        Q(publish_from__isnull=True) | Q(publish_from__lte=now)
    ).filter(
        Q(publish_until__isnull=True) | Q(publish_until__gte=now)
    )
    if category:
        qs = qs.filter(category=category)

    announcements = list(
        qs.annotate(
            priority_order=Case(
                When(priority="URGENT", then=Value(0)),
                When(priority="IMPORTANT", then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        ).order_by("-is_pinned", "priority_order", "-created_at", "-pk")[:50]
    )
    for announcement in announcements:
        announcement.display_title = (
            announcement.title_bisaya
            if language == "bisaya" and announcement.title_bisaya
            else announcement.title
        )
        announcement.display_body = (
            announcement.body_bisaya
            if language == "bisaya" and announcement.body_bisaya
            else announcement.body
        )

    return render(
        request,
        "core/public.html",
        {
            "announcements": announcements,
            "now": now,
            "announcement_categories": Announcement.CATEGORY_CHOICES,
            "announcement_category": category,
            "announcement_language": language,
        },
    )

def public_ticket_create(request):
    form=PublicTicketForm(request.POST or None)
    if request.method=="POST" and form.is_valid():
        obj=form.save(); log_public_ticket(obj)
        notify_roles(
            INCIDENT,
            title="New public report received",
            message=f"Public ticket {obj.ticket_number} ({obj.category}) is waiting for review.",
            target_url=reverse("public_tickets"),
            category="action",
            related_object=obj,
        )
        messages.success(request,f"Your report was received. Reference number: {obj.ticket_number}"); return redirect("public_portal")
    return render(request,"core/public_ticket.html",{"form":form})

def log_public_ticket(obj): AuditLog.objects.create(actor=None,action="PUBLIC_SUBMIT",model_name="PublicIncidentTicket",object_id=str(obj.pk),detail=f"Public ticket submitted: {obj.ticket_number}")

@login_required
def announcements(request):
    if not can(request, *ANNOUNCEMENT_MANAGE, *ANNOUNCEMENT_REVIEW):
        return forbidden(request)

    now = timezone.now()
    qs = Announcement.objects.select_related("created_by", "approved_by")
    status_filter = request.GET.get("status", "").strip()
    category_filter = request.GET.get("category", "").strip()
    status_values = {value for value, _ in Announcement.WORKFLOW_STATUS_CHOICES}
    if status_filter in status_values:
        qs = qs.filter(workflow_status=status_filter)
    else:
        status_filter = ""
    category_values = {value for value, _ in Announcement.CATEGORY_CHOICES}
    if category_filter in category_values:
        qs = qs.filter(category=category_filter)
    else:
        category_filter = ""
    search = request.GET.get("q", "").strip()[:120]
    if search:
        qs = qs.filter(Q(title__icontains=search) | Q(body__icontains=search))

    pending_count = Announcement.objects.filter(workflow_status="FOR_REVIEW").count()
    draft_count = Announcement.objects.filter(
        workflow_status__in=["DRAFT", "CHANGES_REQUESTED"]
    ).count()
    live_count = Announcement.objects.filter(
        workflow_status="APPROVED",
        published=True,
    ).filter(
        Q(publish_from__isnull=True) | Q(publish_from__lte=now)
    ).filter(
        Q(publish_until__isnull=True) | Q(publish_until__gte=now)
    ).count()
    scheduled_count = Announcement.objects.filter(
        workflow_status="APPROVED",
        published=True,
        publish_from__gt=now,
    ).count()

    paginator = Paginator(qs.order_by("-updated_at", "-pk"), 25)
    page_obj = paginator.get_page(request.GET.get("page"))
    can_manage = can(request, *ANNOUNCEMENT_MANAGE)
    can_review = can(request, *ANNOUNCEMENT_REVIEW)
    for announcement in page_obj.object_list:
        announcement.can_review = (
            can_review
            and announcement.workflow_status == "FOR_REVIEW"
            and announcement.created_by_id != request.user.id
        )

    return render(
        request,
        "core/announcements.html",
        {
            "items": page_obj.object_list,
            "page_obj": page_obj,
            "status_filter": status_filter,
            "category_filter": category_filter,
            "search": search,
            "status_choices": Announcement.WORKFLOW_STATUS_CHOICES,
            "category_choices": Announcement.CATEGORY_CHOICES,
            "can_manage_announcements": can_manage,
            "can_review_announcements": can_review,
            "pending_count": pending_count,
            "draft_count": draft_count,
            "live_count": live_count,
            "scheduled_count": scheduled_count,
        },
    )

@login_required
def announcement_create(request):
    if not can(request, *ANNOUNCEMENT_MANAGE):
        return forbidden(request)
    form = AnnouncementForm(
        request.POST or None,
        request.FILES or None,
    )
    return save_announcement_form(request, form, title="Create announcement")


@login_required
def announcement_edit(request, pk):
    if not can(request, *ANNOUNCEMENT_MANAGE):
        return forbidden(request)
    announcement = get_object_or_404(Announcement, pk=pk)
    form = AnnouncementForm(
        request.POST or None,
        request.FILES or None,
        instance=announcement,
    )
    return save_announcement_form(
        request,
        form,
        title="Edit announcement",
        announcement=announcement,
    )


def save_announcement_form(request, form, *, title, announcement=None):
    if request.method == "POST" and form.is_valid():
        action = request.POST.get("action", "draft")
        if action not in {"draft", "submit"}:
            form.add_error(None, "Choose Save draft or Submit for approval.")
        elif (
            action == "submit"
            and form.cleaned_data.get("publish_until")
            and form.cleaned_data["publish_until"] <= timezone.now()
        ):
            form.add_error(
                "publish_until",
                "Choose an end date and time in the future before submitting.",
            )
        else:
            creating = announcement is None
            obj = form.save(commit=False)
            if creating:
                obj.created_by = request.user
            elif request.POST.get("remove_attachment") and not request.FILES.get("attachment"):
                obj.attachment = ""
            obj.workflow_status = "FOR_REVIEW" if action == "submit" else "DRAFT"
            obj.published = False
            obj.approved_by = None
            obj.approved_at = None
            obj.residents_notified_at = None
            obj.review_note = ""
            obj.save()

            log(
                request,
                "CREATE" if creating else "UPDATE",
                obj,
                (
                    "Announcement submitted for independent review."
                    if action == "submit"
                    else "Announcement saved as a draft."
                ),
            )

            if action == "submit":
                notify_roles(
                    ANNOUNCEMENT_REVIEW,
                    actor=request.user,
                    title="Announcement needs approval",
                    message=f"{obj.title} is waiting for independent review.",
                    target_url=f"{reverse('announcements')}?status=FOR_REVIEW",
                    category="action",
                    related_object=obj,
                )
                messages.success(
                    request,
                    "Announcement submitted for review. It will appear publicly after approval and its scheduled start time.",
                )
            else:
                messages.success(request, "Announcement draft saved.")
            return redirect("announcements")

    return render(
        request,
        "core/announcement_form.html",
        {
            "form": form,
            "announcement": announcement,
            "title": title,
            "is_edit": announcement is not None,
        },
    )


@login_required
def announcement_preview(request, pk):
    if not can(request, *ANNOUNCEMENT_MANAGE, *ANNOUNCEMENT_REVIEW):
        return forbidden(request)
    announcement = get_object_or_404(Announcement, pk=pk)
    language = request.GET.get("lang", "en").lower()
    announcement.display_title = (
        announcement.title_bisaya
        if language == "bisaya" and announcement.title_bisaya
        else announcement.title
    )
    announcement.display_body = (
        announcement.body_bisaya
        if language == "bisaya" and announcement.body_bisaya
        else announcement.body
    )
    return render(
        request,
        "core/announcement_preview.html",
        {"announcement": announcement, "language": language},
    )


@login_required
@require_POST
def announcement_review(request, pk):
    if not can(request, *ANNOUNCEMENT_REVIEW):
        return forbidden(request)
    announcement = get_object_or_404(Announcement, pk=pk)
    if announcement.workflow_status != "FOR_REVIEW":
        messages.error(request, "Only announcements awaiting review can be decided.")
        return redirect("announcements")
    if announcement.created_by_id == request.user.id:
        messages.error(request, "An announcement must be approved by someone other than its preparer.")
        return redirect("announcements")

    decision = request.POST.get("decision", "")
    if decision == "changes":
        review_note = request.POST.get("review_note", "").strip()
        if not review_note:
            messages.error(request, "Add a short note explaining the requested changes.")
            return redirect("announcements")
        announcement.workflow_status = "CHANGES_REQUESTED"
        announcement.published = False
        announcement.review_note = review_note[:2000]
        announcement.save(update_fields=[
            "workflow_status", "published", "review_note", "updated_at",
        ])
        log(request, "REQUEST_CHANGES", announcement, review_note[:500])
        notify_user(
            announcement.created_by,
            actor=request.user,
            title="Announcement needs changes",
            message=f"{announcement.title}: {review_note[:450]}",
            target_url=reverse("announcement_edit", args=[announcement.pk]),
            category="action",
            related_object=announcement,
        )
        messages.success(request, "Changes requested. The preparer has been notified.")
    elif decision == "approve":
        if announcement.publish_until and announcement.publish_until <= timezone.now():
            messages.error(request, "This announcement’s end time has passed. Ask the preparer to update its schedule before approval.")
            return redirect("announcements")
        announcement.workflow_status = "APPROVED"
        announcement.published = True
        announcement.review_note = ""
        announcement.approved_by = request.user
        announcement.approved_at = timezone.now()
        announcement.residents_notified_at = None
        announcement.save(update_fields=[
            "workflow_status", "published", "review_note", "approved_by",
            "approved_at", "residents_notified_at", "updated_at",
        ])
        log(request, "APPROVE", announcement, "Announcement independently approved for public display.")
        notify_user(
            announcement.created_by,
            actor=request.user,
            title="Announcement approved",
            message=f"{announcement.title} is approved and will display according to its schedule.",
            target_url=reverse("announcements"),
            category="decision",
            related_object=announcement,
        )
        notify_due_urgent_announcement_residents()
        messages.success(request, "Announcement approved. It will appear on the portal according to its schedule.")
    else:
        messages.error(request, "Choose Approve or Request changes.")
    return redirect("announcements")


@login_required
@require_POST
def announcement_archive(request, pk):
    if not can(request, *ANNOUNCEMENT_MANAGE, *ANNOUNCEMENT_REVIEW):
        return forbidden(request)
    announcement = get_object_or_404(Announcement, pk=pk)
    announcement.workflow_status = "ARCHIVED"
    announcement.published = False
    announcement.is_pinned = False
    announcement.save(update_fields=[
        "workflow_status", "published", "is_pinned", "updated_at",
    ])
    log(request, "ARCHIVE", announcement, "Announcement archived and removed from public display.")
    messages.success(request, "Announcement archived and hidden from the public portal.")
    return redirect("announcements")


def announcement_attachment(request, pk):
    announcement = get_object_or_404(Announcement, pk=pk)
    now = timezone.now()
    is_public = (
        announcement.workflow_status == "APPROVED"
        and announcement.published
        and (not announcement.publish_from or announcement.publish_from <= now)
        and (not announcement.publish_until or announcement.publish_until >= now)
    )
    has_staff_access = request.user.is_authenticated and can(
        request, *ANNOUNCEMENT_MANAGE, *ANNOUNCEMENT_REVIEW
    )
    if not is_public and not has_staff_access:
        return forbidden(request)
    if not announcement.attachment:
        return HttpResponse(status=404)
    try:
        file_handle = announcement.attachment.open("rb")
    except OSError:
        return HttpResponse(status=404)
    content_type = mimetypes.guess_type(announcement.attachment.name)[0]
    return FileResponse(
        file_handle,
        as_attachment=True,
        filename=announcement.attachment.name.rsplit("/", 1)[-1],
        content_type=content_type or "application/octet-stream",
    )


@login_required
def public_tickets(request):
    if not can(request, *INCIDENT):
        return forbidden(request)

    from .fiscal_year import get_active_fiscal_year

    active_year = get_active_fiscal_year()

    items = (
        PublicIncidentTicket.objects
        .filter(created_at__year=active_year)
        .order_by("-created_at", "-pk")
    )

    return render_record_list(
        request,
        title="Public Incident Tickets",
        items=items,
        columns=[
            "ticket_number",
            "reporter_name",
            "category",
            "status",
            "created_at",
        ],
        search_fields=("ticket_number", "reporter_name", "category", "location", "description"),
        filters=({
            "name": "status",
            "label": "Status",
            "choices": PublicIncidentTicket.STATUS,
        },),
        list_url="public_tickets",
        ticket_status_edit_url="public_ticket_transition",
        active_fiscal_year=active_year,
    )


@login_required
@require_POST
def public_ticket_transition(request, pk):
    if not can(request, *INCIDENT):
        return forbidden(request)

    ticket = get_object_or_404(PublicIncidentTicket, pk=pk)
    next_status = request.POST.get("status", "")
    allowed_transitions = {
        "SUBMITTED": {"REVIEW"},
        "REVIEW": {"REFERRED", "CLOSED"},
        "REFERRED": {"REVIEW", "CLOSED"},
        "CLOSED": set(),
    }

    if next_status not in allowed_transitions.get(ticket.status, set()):
        messages.error(request, "That ticket status change is not allowed.")
        return redirect("public_tickets")

    previous_status = ticket.status
    ticket.status = next_status
    ticket.handled_by = request.user
    ticket.save(update_fields=["status", "handled_by", "updated_at"])
    log(
        request,
        "STATUS_CHANGE",
        ticket,
        f"Public ticket status changed from {previous_status} to {next_status}.",
    )
    messages.success(request, f"Ticket {ticket.ticket_number} was updated.")
    return redirect("public_tickets")

# Controlled archive workflow. Records are snapshotted and HMAC-signed; no automatic permanent disposal.

@login_required
@require_POST
def archive_inactive_residents(request):
    if not can(request, *ARCHIVE):
        return forbidden(request)

    cutoff = timezone.now() - timedelta(days=365)
    secret = getattr(settings, "ARCHIVE_HMAC_KEY", settings.SECRET_KEY).encode()
    count = 0

    eligible_residents = Resident.objects.filter(
        status="INACTIVE",
        updated_at__lt=cutoff,
    ).order_by("pk")

    for resident in eligible_residents:
        # Do not create another snapshot if this resident
        # already has an archive record.
        already_archived = ArchiveRecord.objects.filter(
            source_model="Resident",
            source_pk=str(resident.pk),
        ).exists()

        if already_archived:
            continue

        with transaction.atomic():
            # Recheck inside the transaction before creating the snapshot.
            if ArchiveRecord.objects.filter(
                source_model="Resident",
                source_pk=str(resident.pk),
            ).exists():
                continue

            snapshot = {
                field.name: str(getattr(resident, field.name))
                for field in resident._meta.fields
            }

            payload = json.dumps(
                snapshot,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode()

            signature = hmac.new(
                secret,
                payload,
                hashlib.sha256,
            ).hexdigest()

            ArchiveRecord.objects.create(
                source_model="Resident",
                source_pk=str(resident.pk),
                record_snapshot=snapshot,
                archived_by=request.user,
                hmac_sha256=signature,
                reason="Inactive for more than 365 days",
            )

            resident.status = "ARCHIVED"
            resident.save(update_fields=["status", "updated_at"])

            log(
                request,
                "ARCHIVE",
                resident,
                "Snapshot archived and HMAC signed",
            )

            count += 1

    messages.success(
        request,
        f"Archived {count} inactive resident record(s). "
        "Existing archive snapshots were skipped. "
        "No permanent disposal was performed.",
    )
    return redirect("archives")

@login_required
def archives(request):
    if not can(request, *ARCHIVE):
        return forbidden(request)

    return render(
        request,
        "core/archives.html",
        {
            "items": ArchiveRecord.objects.all()[:300],
        },
    )

@login_required
@require_POST
def verify_archives(request):
    if not can(request, *ARCHIVE):
        return forbidden(request)

    secret = getattr(
        settings,
        "ARCHIVE_HMAC_KEY",
        settings.SECRET_KEY,
    ).encode()

    checked = 0
    valid = 0
    invalid = 0

    for record in ArchiveRecord.objects.all().iterator():
        payload = json.dumps(
            record.record_snapshot,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()

        expected_signature = hmac.new(
            secret,
            payload,
            hashlib.sha256,
        ).hexdigest()

        checked += 1

        if hmac.compare_digest(
            expected_signature,
            record.hmac_sha256,
        ):
            valid += 1
        else:
            invalid += 1

            AuditLog.objects.create(
                actor=request.user,
                action="ARCHIVE_INTEGRITY_FAILURE",
                model_name="ArchiveRecord",
                object_id=str(record.pk),
                detail=(
                    "Archive snapshot HMAC verification failed. "
                    "The snapshot was not modified."
                ),
                ip_address=request.META.get("REMOTE_ADDR"),
            )

    messages.success(
        request,
        f"Archive verification completed: {checked} checked, "
        f"{valid} valid, {invalid} failed.",
    )

    return redirect("archives")

@login_required
@require_POST
@transaction.atomic
def restore_archived_resident(request, archive_id):
    if not can(request, *ARCHIVE):
        return forbidden(request)

    archive = get_object_or_404(
        ArchiveRecord.objects.select_for_update(),
        pk=archive_id,
        source_model="Resident",
        restored_at__isnull=True,
    )

    # Step 1: Verify snapshot integrity before using its contents.
    secret = getattr(
        settings,
        "ARCHIVE_HMAC_KEY",
        settings.SECRET_KEY,
    ).encode()

    payload = json.dumps(
        archive.record_snapshot,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode()

    expected_signature = hmac.new(
        secret,
        payload,
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(
        expected_signature,
        archive.hmac_sha256,
    ):
        AuditLog.objects.create(
            actor=request.user,
            action="ARCHIVE_RESTORE_INTEGRITY_FAILURE",
            model_name="ArchiveRecord",
            object_id=str(archive.pk),
            detail="Restoration blocked because the snapshot signature is invalid.",
            ip_address=request.META.get("REMOTE_ADDR"),
        )
        messages.error(
            request,
            "Restoration blocked: archive integrity verification failed.",
        )
        return redirect("archives")

    # Step 2: Validate the snapshot structure.
    snapshot = archive.record_snapshot

    if not isinstance(snapshot, dict):
        messages.error(
            request,
            "Restoration blocked: the archive snapshot is invalid.",
        )
        return redirect("archives")

    required_fields = {
        "id",
        "first_name",
        "middle_name",
        "last_name",
        "suffix",
        "birth_date",
        "sex",
        "household_no",
        "sitio_purok",
        "address",
        "contact_number",
        "status",
        "notes",
        "created_at",
        "updated_at",
    }

    if not required_fields.issubset(snapshot):
        messages.error(
            request,
            "Restoration blocked: the archive snapshot has an unsupported format.",
        )
        return redirect("archives")

    if str(snapshot["id"]) != str(archive.source_pk):
        messages.error(
            request,
            "Restoration blocked: the resident ID does not match the archive.",
        )
        return redirect("archives")

    original_status = snapshot["status"]

    if original_status not in {
        "PENDING",
        "ACTIVE",
        "INACTIVE",
        "ARCHIVED",
    }:
        messages.error(
            request,
            "Restoration blocked: the archived resident status is invalid.",
        )
        return redirect("archives")

    if original_status == "ARCHIVED":
        messages.error(
            request,
            "Restoration blocked: the snapshot has no original active status.",
        )
        return redirect("archives")

    # Step 3: Find the original resident, if it still exists.
    resident = Resident.objects.filter(
        pk=archive.source_pk
    ).first()

    try:
        if resident is not None:
            # The original record remains in the database.
            # Only restore it if it is still archived.
            if resident.status != "ARCHIVED":
                messages.error(
                    request,
                    "Restoration blocked: the existing resident is not archived.",
                )
                return redirect("archives")

            # Restore the original values without inserting a duplicate.
            resident.first_name = snapshot["first_name"]
            resident.middle_name = snapshot["middle_name"]
            resident.last_name = snapshot["last_name"]
            resident.suffix = snapshot["suffix"]

            birth_date = snapshot["birth_date"]
            resident.birth_date = (
                Resident._meta.get_field("birth_date").to_python(
                    birth_date
                )
                if birth_date not in (None, "", "None")
                else None
            )

            resident.sex = snapshot["sex"]
            resident.household_no = snapshot["household_no"]
            resident.sitio_purok = snapshot["sitio_purok"]
            resident.address = snapshot["address"]
            resident.contact_number = snapshot["contact_number"]
            resident.status = original_status
            resident.notes = snapshot["notes"]

            resident.created_at = (
                Resident._meta.get_field("created_at").to_python(
                    snapshot["created_at"]
                )
            )
            resident.updated_at = (
                Resident._meta.get_field("updated_at").to_python(
                    snapshot["updated_at"]
                )
            )

            # Support both newer and legacy creator snapshot formats.
            if "created_by_id" in snapshot:
                user_id = snapshot["created_by_id"]
                resident.created_by_id = (
                    Resident._meta.get_field(
                        "created_by"
                    ).target_field.to_python(user_id)
                    if user_id not in (None, "", "None")
                    else None
                )
            else:
                creator = snapshot.get("created_by")

                if creator in (None, "", "None"):
                    resident.created_by = None
                else:
                    raise ValueError(
                        "The legacy creator value cannot be safely resolved."
                    )

            resident.save()

        else:
            # The original resident no longer exists.
            # Re-create it only after verifying the snapshot.
            field_values = {}

            for field in Resident._meta.concrete_fields:
                name = field.name

                if name == "id":
                    field_values["id"] = field.to_python(
                        snapshot["id"]
                    )

                elif name == "created_by":
                    if "created_by_id" in snapshot:
                        user_id = snapshot["created_by_id"]
                    else:
                        creator = snapshot.get("created_by")

                        if creator in (None, "", "None"):
                            user_id = None
                        else:
                            raise ValueError(
                                "The legacy creator value cannot be safely resolved."
                            )

                    field_values["created_by_id"] = (
                        field.target_field.to_python(user_id)
                        if user_id not in (None, "", "None")
                        else None
                    )

                elif name == "birth_date":
                    value = snapshot.get(name)
                    field_values[name] = (
                        field.to_python(value)
                        if value not in (None, "", "None")
                        else None
                    )

                elif name in {"created_at", "updated_at"}:
                    field_values[name] = field.to_python(
                        snapshot[name]
                    )

                elif name in snapshot:
                    value = snapshot[name]
                    field_values[name] = (
                        None
                        if value == "None" and field.null
                        else field.to_python(value)
                    )

            resident = Resident(**field_values)
            resident.save(force_insert=True)

    except (
        TypeError,
        ValueError,
        OverflowError,
        IntegrityError,
    ):
        messages.error(
            request,
            "Restoration failed: the snapshot contains invalid or "
            "incompatible values. No restoration was completed.",
        )
        return redirect("archives")

    # Step 4: Mark the archive as restored.
    archive.restored_at = timezone.now()
    archive.restored_by = request.user
    archive.save(
        update_fields=["restored_at", "restored_by"]
    )

    # Step 5: Record the operation in the audit log.
    AuditLog.objects.create(
        actor=request.user,
        action="RESTORE",
        model_name="Resident",
        object_id=str(resident.pk),
        detail=(
            f"Resident restored from archive record #{archive.pk}."
        ),
        ip_address=request.META.get("REMOTE_ADDR"),
    )

    messages.success(
        request,
        f"Resident record #{resident.pk} was successfully restored.",
    )

    return redirect("archives")

@login_required
def sync_status(request):
    if not can(request,*ADMIN): return forbidden(request)
    return render_record_list(
        request,
        title="Offline Sync Outbox",
        items=SyncOutbox.objects.all().order_by("created_at", "pk"),
        columns=["entity_type", "entity_id", "status", "attempt_count", "created_at"],
        search_fields=("entity_type", "entity_id", "last_error"),
        filters=({"name": "status", "label": "Status", "choices": SyncOutbox.STATUS},),
        list_url="sync_status",
        create_url=None,
        note="Outbox and HMAC event records are scaffolding only. No cloud endpoint or conflict resolver is configured.",
    )
# ==========================================================
# USER REGISTRY — restricted account management
# ==========================================================

User = get_user_model()


def is_user_registry_admin(user):
    return (
        user.is_authenticated
        and (
            user.is_superuser
            or user.groups.filter(name="System Administrator").exists()
        )
    )


@login_required
def user_registry(request):
    if not is_user_registry_admin(request.user):
        return forbidden(request)

    query = request.GET.get("q", "").strip()

    users = User.objects.prefetch_related("groups").order_by("username")

    if query:
        users = users.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(email__icontains=query)
            | Q(groups__name__icontains=query)
        ).distinct()

    return render(
        request,
        "core/user_registry.html",
        {
            "users": users[:300],
            "query": query,
            "total_users": User.objects.count(),
            "active_users": User.objects.filter(is_active=True).count(),
            "roles": Group.objects.order_by("name"),
        },
    )


@login_required
def user_registry_create(request):
    if not is_user_registry_admin(request.user):
        return forbidden(request)

    form = UserRegistryCreateForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        user = User.objects.create_user(
            username=form.cleaned_data["username"],
            password=form.cleaned_data["password"],
            first_name=form.cleaned_data["first_name"].strip(),
            last_name=form.cleaned_data["last_name"].strip(),
            email=form.cleaned_data["email"].strip(),
            is_active=form.cleaned_data["is_active"],
        )

        user.groups.add(form.cleaned_data["role"])

        log(
            request,
            "CREATE",
            user,
            f"User account created and assigned role "
            f"{form.cleaned_data['role'].name}",
        )

        messages.success(request, "User account created successfully.")
        return redirect("user_registry")

    return render(
        request,
        "core/user_registry_form.html",
        {"form": form, "title": "Create User Account"},
    )

@login_required
def user_registry_edit(request, pk):
    if not is_user_registry_admin(request.user):
        return forbidden(request)

    user = get_object_or_404(User, pk=pk)

    # Privileged accounts must be managed through Django Admin.
    if user.is_superuser:
        messages.error(
            request,
            "Superuser accounts must be managed through Django Admin.",
        )
        return redirect("user_registry")

    form = UserRegistryEditForm(
        request.POST or None,
        user=user,
    )

    if request.method == "POST" and form.is_valid():
        selected_role = form.cleaned_data["role"]
        new_is_active = form.cleaned_data["is_active"]

        # Prevent an administrator from deactivating their own account.
        if user.pk == request.user.pk and not new_is_active:
            messages.error(
                request,
                "You cannot deactivate your own account."
            )
            return redirect("user_registry")

        # Protect the last active System Administrator.
        currently_admin = (
            user.is_active
            and user.groups.filter(
                name="System Administrator"
            ).exists()
        )

        will_remain_admin = (
            new_is_active
            and selected_role.name == "System Administrator"
        )

        if currently_admin and not will_remain_admin:
            other_admins = User.objects.filter(
                is_active=True,
                groups__name="System Administrator",
            ).exclude(pk=user.pk).distinct()

            if not other_admins.exists():
                messages.error(
                    request,
                    "You cannot deactivate or remove the role "
                    "from the last active System Administrator."
                )
                return redirect("user_registry")
        user.first_name = form.cleaned_data["first_name"].strip()
        user.last_name = form.cleaned_data["last_name"].strip()
        user.email = form.cleaned_data["email"].strip()
        user.is_active = form.cleaned_data["is_active"]

        new_password = form.cleaned_data["new_password"]
        if new_password:
            user.set_password(new_password)

        user.save()

        # Replace the user's role with the selected existing role.
        user.groups.set([form.cleaned_data["role"]])

        log(
            request,
            "UPDATE",
            user,
            f"User account details updated; role set to "
            f"{form.cleaned_data['role'].name}",
        )

        messages.success(request, "User account updated successfully.")
        return redirect("user_registry")

    return render(
        request,
        "core/user_registry_form.html",
        {
            "form": form,
            "title": f"Edit User: {user.username}",
            "user_account": user,
        },
    )

@transaction.atomic
def resident_register(request):
    if request.user.is_authenticated:
        messages.info(request, "You are already logged in.")
        return redirect("dashboard")

    form = ResidentAccountRegistrationForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        User = get_user_model()

        try:
            user = User.objects.create_user(
                username=form.cleaned_data["username"].strip(),
                password=form.cleaned_data["password"],
                first_name=form.cleaned_data["first_name"].strip(),
                last_name=form.cleaned_data["last_name"].strip(),
                email=form.cleaned_data["email"].strip(),
                is_active=False,
            )

            application = ResidentAccountApplication.objects.create(
                user=user,

                # PERSONAL INFORMATION
                first_name=form.cleaned_data["first_name"].strip(),
                middle_name=form.cleaned_data["middle_name"].strip(),
                last_name=form.cleaned_data["last_name"].strip(),
                suffix=form.cleaned_data["suffix"].strip(),
                birth_date=form.cleaned_data["birth_date"],
                sex=form.cleaned_data["sex"],
                civil_status=form.cleaned_data["civil_status"],

                # CONTACT AND ADDRESS
                contact_number=form.cleaned_data["contact_number"].strip(),
                address=form.cleaned_data["address"].strip(),
                sitio_purok=form.cleaned_data["sitio_purok"],
                household_no=form.cleaned_data["household_no"].strip(),

                # OCCUPATION
                occupation=form.cleaned_data["occupation"],
                other_occupation=form.cleaned_data["other_occupation"].strip(),

                # SPOUSE INFORMATION
                spouse_first_name=form.cleaned_data["spouse_first_name"].strip(),
                spouse_middle_name=form.cleaned_data["spouse_middle_name"].strip(),
                spouse_last_name=form.cleaned_data["spouse_last_name"].strip(),
                spouse_birth_date=form.cleaned_data["spouse_birth_date"],
                spouse_occupation=form.cleaned_data["spouse_occupation"].strip(),
                spouse_contact_number=form.cleaned_data["spouse_contact_number"].strip(),

                # APPLICATION STATUS
                status=ResidentAccountApplication.STATUS_PENDING,
            )

        except IntegrityError:
            form.add_error(
                "username",
                "This username is already taken. Please choose another.",
            )

        else:
            notify_roles(
                SECRETARY,
                title="Resident account application needs review",
                message=(
                    f"{application.first_name} {application.last_name} "
                    "submitted a resident account application for review."
                ),
                target_url=reverse("resident_application_list"),
                category="action",
                related_object=application,
            )
            messages.success(
                request,
                "Registration submitted successfully. Your account "
                "will remain inactive until authorized barangay staff "
                "verify your information.",
            )
            return redirect("resident_register")

    return render(
        request,
        "core/resident_register.html",
        {"form": form},
    )

def can_review_resident_applications(user):
    return (
        user.is_authenticated
        and (
            user.is_superuser
            or user.groups.filter(
                name__in=[
                    "System Administrator",
                    "Barangay Secretary",
                ]
            ).exists()
        )
    )


@login_required
@user_passes_test(can_review_resident_applications)
def resident_application_list(request):
    from .fiscal_year import get_active_fiscal_year

    active_year = get_active_fiscal_year()

    # Base queryset: applications submitted during the active year.
    base_queryset = ResidentAccountApplication.objects.filter(
        created_at__year=active_year
    )

    applications = (
        base_queryset
        .select_related("user", "resident", "reviewed_by")
        .order_by("-created_at")
    )

    # Status filter.
    status = request.GET.get("status", "PENDING").upper()

    allowed_statuses = {
        ResidentAccountApplication.STATUS_PENDING,
        ResidentAccountApplication.STATUS_APPROVED,
        ResidentAccountApplication.STATUS_REJECTED,
        "ALL",
    }

    if status not in allowed_statuses:
        status = "PENDING"

    if status != "ALL":
        applications = applications.filter(status=status)

    # Search filter.
    search = request.GET.get("q", "").strip()

    if search:
        applications = applications.filter(
            Q(user__username__icontains=search)
            | Q(user__first_name__icontains=search)
            | Q(user__last_name__icontains=search)
            | Q(contact_number__icontains=search)
            | Q(address__icontains=search)
        )

    # Active fiscal year application counts.
    counts = {
        "pending": base_queryset.filter(
            status=ResidentAccountApplication.STATUS_PENDING
        ).count(),

        "approved": base_queryset.filter(
            status=ResidentAccountApplication.STATUS_APPROVED
        ).count(),

        "rejected": base_queryset.filter(
            status=ResidentAccountApplication.STATUS_REJECTED
        ).count(),

        "unlinked": base_queryset.filter(
            status=ResidentAccountApplication.STATUS_APPROVED,
            resident__isnull=True,
        ).count(),
    }

    return render(
        request,
        "core/resident_application_list.html",
        {
            "applications": applications,
            "counts": counts,
            "selected_status": status,
            "search": search,
            "active_fiscal_year": active_year,
        },
    )

@login_required
@require_POST
@user_passes_test(can_review_resident_applications)
@transaction.atomic
def review_resident_application(request, application_id):
    application = get_object_or_404(
        ResidentAccountApplication.objects.select_for_update().select_related(
            "user"
        ),
        pk=application_id,
    )

    if application.status != ResidentAccountApplication.STATUS_PENDING:
        messages.warning(
            request,
            "This application has already been reviewed.",
        )
        return redirect("resident_application_list")

    action = request.POST.get("action")
    review_notes = request.POST.get("review_notes", "").strip()

    if action not in {"approve", "reject"}:
        messages.error(request, "Invalid review action.")
        return redirect("resident_application_list")

    if action == "reject" and not review_notes:
        messages.error(
            request,
            "Please provide a reason before rejecting an application.",
        )
        return redirect("resident_application_list")

    application.reviewed_by = request.user
    application.reviewed_at = timezone.now()
    application.review_notes = review_notes

    if action == "approve":
        application.status = ResidentAccountApplication.STATUS_APPROVED
        application.user.is_active = True
        application.user.save(update_fields=["is_active"])
        message = (
            f"Account '{application.user.username}' approved and activated."
        )
        audit_action = "APPROVE"
    else:
        application.status = ResidentAccountApplication.STATUS_REJECTED
        application.user.is_active = False
        application.user.save(update_fields=["is_active"])
        message = (
            f"Application for '{application.user.username}' rejected."
        )
        audit_action = "REJECT"

    application.save(
        update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "review_notes",
            "updated_at",
        ]
    )

    log(
        request,
        audit_action,
        application,
        f"Resident account application "
        f"{'approved' if action == 'approve' else 'rejected'}. "
        f"Review notes: {review_notes or 'None'}",
    )

    decision_title = (
        "Resident account application approved"
        if action == "approve"
        else "Resident account application rejected"
    )
    decision_message = (
        "Your account is approved. Barangay staff will link your resident "
        "record before resident services become available."
        if action == "approve"
        else f"Your application was rejected. Review reason: {review_notes}"
    )
    notify_user(
        application.user,
        actor=request.user,
        title=decision_title,
        message=decision_message,
        target_url=reverse("public_portal"),
        category="decision",
        related_object=application,
    )
    if action == "approve":
        notify_roles(
            SECRETARY,
            actor=request.user,
            title="Approved resident account needs resident linking",
            message=(
                f"{application.first_name} {application.last_name} was approved. "
                "Link the account to a resident record or create one from the application."
            ),
            target_url=reverse(
                "resident_application_verify",
                args=[application.pk],
            ),
            category="action",
            related_object=application,
        )

    messages.success(request, message)
    return redirect("resident_application_list")

@login_required
@user_passes_test(
    lambda user: (
        user.is_superuser
        or user.groups.filter(
            name__in=["System Administrator", "Barangay Secretary"]
        ).exists()
    )
)
def resident_application_verify(request, application_id):
    application = get_object_or_404(
        ResidentAccountApplication.objects.select_related("user", "resident"),
        pk=application_id,
        status=ResidentAccountApplication.STATUS_APPROVED,
    )

    if application.resident_id:
        messages.info(request, "This application is already linked to a resident record.")
        return redirect("resident_application_list")

    q = request.GET.get("q", "").strip()
    residents_qs = Resident.objects.all().order_by("last_name", "first_name")

    if q:
        residents_qs = residents_qs.filter(
            Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
            | Q(household_no__icontains=q)
            | Q(contact_number__icontains=q)
        )

    return render(
        request,
        "core/resident_application_verify.html",
        {
            "application": application,
            "residents": residents_qs[:100],
            "search": q,
        },
    )

@login_required
@user_passes_test(can_review_resident_applications)
@require_POST
@transaction.atomic
def resident_application_link(request, application_id, resident_id):
    application = get_object_or_404(
        ResidentAccountApplication.objects.select_for_update(),
        pk=application_id,
        status=ResidentAccountApplication.STATUS_APPROVED,
        resident__isnull=True,
    )
    resident = get_object_or_404(
        Resident.objects.select_for_update(),
        pk=resident_id,
    )

    # Prevent accidentally linking multiple accounts to one resident.
    if ResidentAccountApplication.objects.filter(
        resident=resident
    ).exclude(pk=application.pk).exists():
        messages.error(
            request,
            "This resident record is already linked to another account.",
        )
        return redirect(
            "resident_application_verify",
            application_id=application.pk,
        )

    application.resident = resident
    application.save(update_fields=["resident", "updated_at"])

    notify_user(
        application.user,
        actor=request.user,
        title="Resident record linked to your account",
        message=(
            f"Your account is linked to resident record #{resident.pk}. "
            f"Current resident status: {resident.get_status_display()}."
        ),
        target_url=reverse("resident_certificate_list"),
        category="decision",
        related_object=application,
    )

    AuditLog.objects.create(
        actor=request.user,
        action="LINK",
        model_name="ResidentAccountApplication",
        object_id=str(application.pk),
        detail=f"Linked approved account to resident ID {resident.pk}",
        ip_address=request.META.get("REMOTE_ADDR"),
    )

    messages.success(
        request,
        f"Account '{application.user.username}' was linked to resident record #{resident.pk}.",
    )
    return redirect("resident_application_list")

@login_required
@user_passes_test(can_review_resident_applications)
def resident_application_create_resident(request, application_id):
    application = get_object_or_404(
        ResidentAccountApplication.objects.select_related("user"),
        pk=application_id,
        status=ResidentAccountApplication.STATUS_APPROVED,
        resident__isnull=True,
    )

    # GET THE EXISTING HOUSEHOLD, IF AVAILABLE
    household_initial = None

    if application.household_no:
        household_initial = Household.objects.filter(
            household_no=application.household_no
        ).first()

    # PREPOPULATE THE RESIDENT FORM FROM THE VERIFIED APPLICATION
    initial = {
        # PERSONAL INFORMATION
        "first_name": application.first_name,
        "middle_name": application.middle_name,
        "last_name": application.last_name,
        "suffix": application.suffix,
        "birth_date": application.birth_date,
        "sex": application.sex,
        "civil_status": application.civil_status,

        # CONTACT AND ADDRESS
        "contact_number": application.contact_number,
        "address": application.address,
        "sitio_purok": application.sitio_purok,
        "household_no": household_initial.pk if household_initial else None,

        # OCCUPATION
        "occupation": application.occupation,
        "other_occupation": application.other_occupation,

        # SPOUSE INFORMATION
        "spouse_first_name": application.spouse_first_name,
        "spouse_middle_name": application.spouse_middle_name,
        "spouse_last_name": application.spouse_last_name,
        "spouse_birth_date": application.spouse_birth_date,
        "spouse_occupation": application.spouse_occupation,
        "spouse_contact_number": application.spouse_contact_number,
    }

    form = ResidentForm(
        request.POST or None,
        initial=initial if request.method == "GET" else None,
    )

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            application = get_object_or_404(
                ResidentAccountApplication.objects.select_for_update(),
                pk=application_id,
                status=ResidentAccountApplication.STATUS_APPROVED,
                resident__isnull=True,
            )

            resident = form.save(commit=False)
            resident.created_by = request.user
            resident.status = "ACTIVE"
            resident.save()

            application.resident = resident
            application.save(update_fields=["resident", "updated_at"])

            notify_user(
                application.user,
                actor=request.user,
                title="Resident record created and linked",
                message=(
                    "Your verified application was used to create and link "
                    f"active resident record #{resident.pk}."
                ),
                target_url=reverse("resident_certificate_list"),
                category="decision",
                related_object=application,
            )

            AuditLog.objects.create(
                actor=request.user,
                action="CREATE",
                model_name="Resident",
                object_id=str(resident.pk),
                detail=(
                    "Resident record created after staff verification "
                    f"and linked to application #{application.pk}"
                ),
                ip_address=request.META.get("REMOTE_ADDR"),
            )

        messages.success(
            request,
            f"Resident record #{resident.pk} was created and linked successfully.",
        )
        return redirect("resident_application_list")

    return render(
        request,
        "core/resident_application_create_resident.html",
        {
            "form": form,
            "application": application,
        },
    )

@login_required
def case_proceeding_create(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    case = get_object_or_404(BarangayCase, pk=pk)
    if not can_access_case(request, case):
        return forbidden(request)
    # Prevent recording proceedings for finalized cases.
    if case.status in ["SETTLED", "CLOSED"]:
        messages.warning(
            request,
            "Proceedings cannot be recorded because this case "
            "has already been settled or closed.",
        )
        return redirect("case_detail", pk=case.pk)
    if request.method == "POST":
        form = CaseProceedingForm(request.POST)

        if form.is_valid():
            proceeding = form.save(commit=False)
            proceeding.case = case
            proceeding.recorded_by = request.user
            proceeding.save()

            # Automatically update case status when proceedings are recorded.
            if case.status in ["FILED", "SCHEDULED"]:
                case.status = "IN_PROGRESS"
                case.save(update_fields=["status", "updated_at"])

                log(
                    request,
                    "STATUS_UPDATE",
                    case,
                    "Case status automatically changed to IN_PROGRESS after recording proceedings.",
                )
            log(
                request,
                "CREATE",
                case,
                f"Case proceeding recorded: {proceeding.title}",
            )

            messages.success(
                request,
                "Case proceeding successfully recorded.",
            )

            return redirect("case_detail", pk=case.pk)

    else:
        form = CaseProceedingForm()

    # Limit hearing choices to hearings belonging to this case.
    form.fields["hearing"].queryset = case.hearings.all().order_by(
        "-scheduled_at"
    )

    return render(
        request,
        "core/case_proceeding_form.html",
        {
            "form": form,
            "case": case,
        },
    )

@login_required
def case_settlement_create(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    case = get_object_or_404(BarangayCase, pk=pk)
    if not can_access_case(request, case):
        return forbidden(request)
    if case.status in ["SETTLED", "CLOSED"]:
        messages.warning(
            request,
            "This case is finalized. No additional settlement can be recorded.",
        )
        return redirect("case_detail", pk=case.pk)
    if request.method == "POST":
        form = CaseSettlementForm(request.POST)

        if form.is_valid():
            settlement = form.save(commit=False)
            settlement.case = case
            settlement.prepared_by = request.user
            settlement.compliance_status = (
                "PENDING" if settlement.outcome == "SETTLED" else "NOT_APPLICABLE"
            )
            outcome_status = {
                "SETTLED": "SETTLED",
                "UNSETTLED": "IN_PROGRESS",
                "REFERRED": "REFERRED",
                "WITHDRAWN": "CLOSED",
            }
            previous_status = case.status

            with transaction.atomic():
                settlement.save()
                case.status = outcome_status[settlement.outcome]
                case.save(update_fields=["status", "updated_at"])
                log(
                    request,
                    "STATUS_UPDATE",
                    case,
                    f"Case status changed from {previous_status} to {case.status} "
                    f"based on settlement outcome {settlement.outcome}.",
                )
                log(
                    request,
                    "CREATE",
                    case,
                    f"Case settlement recorded: {settlement.outcome}",
                )
                assigned_users = [
                    assignment.assigned_to
                    for assignment in CaseAssignment.objects.filter(
                        case=case,
                        is_active=True,
                    ).select_related("assigned_to")
                ]
                notify_users(
                    assigned_users,
                    actor=request.user,
                    title=f"Case {case.case_number} outcome recorded",
                    message=(
                        f"Outcome: {settlement.get_outcome_display()}. "
                        f"Case status is now {case.get_status_display().lower()}."
                        + (
                            f" Compliance follow-up is due "
                            f"{settlement.compliance_deadline:%b %d, %Y}."
                            if settlement.outcome == "SETTLED"
                            and settlement.compliance_deadline
                            else ""
                        )
                    ),
                    target_url=reverse("case_detail", args=[case.pk]),
                    category="decision",
                    related_object=case,
                )

            messages.success(
                request,
                "Case settlement record successfully saved.",
            )

            return redirect("case_detail", pk=case.pk)

    else:
        form = CaseSettlementForm()

    return render(
        request,
        "core/case_settlement_form.html",
        {
            "form": form,
            "case": case,
        },
    )


@login_required
def case_settlement_compliance(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    settlement = get_object_or_404(
        CaseSettlement.objects.select_related("case"),
        pk=pk,
    )
    case = settlement.case
    if not can_access_case(request, case):
        return forbidden(request)
    if settlement.outcome != "SETTLED":
        return forbidden(request)

    if request.method == "POST":
        form = CaseSettlementComplianceForm(
            request.POST,
            instance=settlement,
        )
        if form.is_valid():
            previous_status = settlement.compliance_status
            changed = form.has_changed()
            settlement = form.save()
            if changed:
                log(
                    request,
                    "UPDATE_SETTLEMENT_COMPLIANCE",
                    case,
                    f"Settlement #{settlement.pk} compliance changed from "
                    f"{previous_status} to {settlement.compliance_status}.",
                )
                assigned_users = [
                    assignment.assigned_to
                    for assignment in CaseAssignment.objects.filter(
                        case=case,
                        is_active=True,
                    ).select_related("assigned_to")
                ]
                notify_users(
                    assigned_users,
                    actor=request.user,
                    title=f"Settlement follow-up updated: {case.case_number}",
                    message=(
                        f"Agreement compliance is now "
                        f"{settlement.get_compliance_status_display().lower()}."
                    ),
                    target_url=reverse("case_detail", args=[case.pk]),
                    category="update",
                    related_object=case,
                )
            messages.success(request, "Settlement follow-up was updated.")
            return redirect(f"{reverse('case_detail', args=[case.pk])}#case-settlements")
    else:
        form = CaseSettlementComplianceForm(instance=settlement)

    return render(
        request,
        "core/case_settlement_compliance_form.html",
        {"form": form, "case": case, "settlement": settlement},
    )

@login_required
def case_document_upload(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    case = get_object_or_404(BarangayCase, pk=pk)
    if not can_access_case(request, case):
        return forbidden(request)

    if request.method == "POST":
        form = CaseDocumentForm(
            request.POST,
            request.FILES,
        )

        if form.is_valid():
            document = form.save(commit=False)
            document.case = case
            document.uploaded_by = request.user
            document.confidential = True
            document.save()

            log(
                request,
                "UPLOAD",
                case,
                f"Case document uploaded: {document.title}",
            )

            messages.success(
                request,
                "Case document successfully uploaded.",
            )

            return redirect("case_detail", pk=case.pk)

    else:
        form = CaseDocumentForm()

    return render(
        request,
        "core/case_document_upload.html",
        {
            "form": form,
            "case": case,
        },
    )

@login_required
def case_document_view(request, pk):
    if not can(request, *CASES):
        return forbidden(request)

    document = get_object_or_404(
        CaseDocument.objects.select_related("case"),
        pk=pk,
    )

    case = document.case
    if not can_access_case(request, case):
        return forbidden(request)

    # Confidential Case Document Access Control
    allowed_roles = [
        "Punong Barangay",
        "Barangay Secretary",
    ]

    can_view_document = can(
        request,
        *allowed_roles,
    )

    if not can_view_document:
        is_assigned_lupon = (
            can(request, "Lupon Personnel")
            and CaseAssignment.objects.filter(
                case=case,
                assigned_to=request.user,
                is_active=True,
            ).exists()
        )

        can_view_document = is_assigned_lupon

    if not can_view_document:
        return forbidden(request)

    if not document.file:
        messages.error(request, "Document file is missing.")
        return redirect("case_detail", pk=case.pk)

    from django.http import FileResponse
    import mimetypes

    content_type, _ = mimetypes.guess_type(document.file.name)

    if not content_type:
        content_type = "application/octet-stream"

    return FileResponse(
        document.file.open("rb"),
        content_type=content_type,
        as_attachment=False,
        filename=document.file.name.split("/")[-1],
    )

@login_required
def case_confidential_notes_edit(request, pk):
    case = get_object_or_404(BarangayCase, pk=pk)
    if not can(request, *CASES) or not can_access_case(request, case):
        return forbidden(request)

    if request.method == "POST":
        form = ConfidentialCaseNotesForm(
            request.POST,
            instance=case,
        )

        if form.is_valid():
            case = form.save()

            log(
                request,
                "UPDATE_CONFIDENTIAL_NOTES",
                case,
                f"Confidential case notes updated for case {case.case_number}.",
            )


            log(
                request,
                "UPDATE",
                case,
                f"Confidential case notes updated for case {case.case_number}.",
            )

            messages.success(
                request,
                "Confidential case notes successfully updated.",
            )

            return redirect("case_detail", pk=case.pk)

    else:
        form = ConfidentialCaseNotesForm(instance=case)

    return render(
        request,
        "core/case_confidential_notes_form.html",
        {
            "form": form,
            "case": case,
        },
    )


@login_required
def my_transactions(request):
    from .fiscal_year import get_active_fiscal_year

    active_year = get_active_fiscal_year()

    user_groups = list(
        request.user.groups.values_list("name", flat=True)
    )

    is_secretary = "Barangay Secretary" in user_groups
    is_treasurer = "Barangay Treasurer" in user_groups

    is_resident = not request.user.is_superuser and not any(
        group in user_groups
        for group in [
            "System Administrator",
            "Barangay Treasurer",
            "Barangay Secretary",
            "Punong Barangay",
        ]
    )

    transactions = FinancialTransaction.objects.none()
    certificate_requests = CertificateRequest.objects.none()

    # Residents and secretaries see their own certificate requests.
    if is_resident or is_secretary:
        certificate_requests = (
            CertificateRequest.objects
            .filter(
                requested_by=request.user,
                created_at__year=active_year,
            )
            .order_by("-created_at")
        )

    # Treasurers see their own financial transactions.
    elif is_treasurer:
        transactions = (
            FinancialTransaction.objects
            .filter(
                entered_by=request.user,
                transaction_date__year=active_year,
            )
            .order_by("-transaction_date", "-created_at")
        )

    # Other authorized users see their own financial transactions.
    else:
        transactions = (
            FinancialTransaction.objects
            .filter(
                entered_by=request.user,
                transaction_date__year=active_year,
            )
            .order_by("-transaction_date", "-created_at")
        )

    return render(
        request,
        "core/my_transactions.html",
        {
            "transactions": transactions,
            "certificate_requests": certificate_requests,
            "is_resident": is_resident or is_secretary,
            "active_fiscal_year": active_year,
        },
    )

@login_required
@require_POST
def change_active_fiscal_year(request):
    from django.utils.http import url_has_allowed_host_and_scheme
    from .fiscal_year import get_fiscal_year_activation_error

    if not request.user.is_superuser:
        return forbidden(request)

    year_value = request.POST.get(
        "active_fiscal_year", ""
    ).strip()

    try:
        selected_year = int(year_value)
    except (TypeError, ValueError):
        messages.error(
            request,
            "Please enter a valid fiscal year."
        )
        selected_year = None

    if selected_year is not None:
        if selected_year < 2000 or selected_year > 2100:
            messages.error(
                request,
                "Fiscal year must be between 2000 and 2100."
            )
        else:
            activation_error = get_fiscal_year_activation_error(
                selected_year
            )
            if activation_error:
                messages.error(request, activation_error)
            else:
                settings_obj, created = BarangaySettings.objects.get_or_create(
                    pk=1
                )

                old_year = settings_obj.active_fiscal_year
                settings_obj.active_fiscal_year = selected_year
                settings_obj.save(
                    update_fields=["active_fiscal_year"]
                )

                if old_year != selected_year:
                    log(
                        request,
                        "UPDATE",
                        settings_obj,
                        f"Active fiscal year changed from {old_year} "
                        f"to {selected_year}."
                    )

                messages.success(
                    request,
                    f"Active Fiscal Year successfully changed to {selected_year}."
                )

    # Return to the page where the user changed the fiscal year.
    next_url = (
        request.POST.get("next", "").strip()
        or request.META.get("HTTP_REFERER", "")
    )

    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)

    return redirect("dashboard")


def _designated_meeting_secretary_name():
    secretary = get_user_model().objects.filter(
        groups__name="Barangay Secretary",
        is_active=True,
    ).order_by("pk").first()
    if not secretary:
        return ""
    return secretary.get_full_name().strip() or secretary.get_username()


def _meeting_content_snapshot(meeting):
    return {
        "opening_notes": meeting.opening_notes,
        "adjournment_notes": meeting.adjournment_notes,
        "attendees": [
            {
                "full_name": row.full_name,
                "position": row.position,
                "attendance_status": row.attendance_status,
                "notes": row.notes,
            }
            for row in meeting.attendees.order_by("sort_order", "pk")
        ],
        "agenda_items": [
            {
                "title": row.title,
                "discussion": row.discussion,
                "decision": row.decision,
                "action_owner": row.action_owner,
                "due_date": row.due_date.isoformat() if row.due_date else "",
            }
            for row in meeting.agenda_items.order_by("sort_order", "pk")
        ],
    }


def _meeting_form_context(request, meeting, *, is_new=False):
    from .meeting_ai import meeting_ai_is_configured

    if request.method == "POST":
        form = MonthlyMeetingForm(request.POST, instance=meeting)
        attendees = MonthlyMeetingAttendeeFormSet(
            request.POST,
            instance=meeting,
            prefix="attendees",
        )
        agenda_items = MonthlyMeetingAgendaItemFormSet(
            request.POST,
            instance=meeting,
            prefix="agenda",
        )
    else:
        initial = {}
        if is_new:
            initial = {
                "meeting_date": timezone.localdate(),
                "start_time": datetime.time(9, 0),
                "presiding_officer": (
                    BarangaySettings.objects.filter(pk=1)
                    .values_list("punong_barangay_name", flat=True)
                    .first()
                    or ""
                ),
            }
        form = MonthlyMeetingForm(instance=meeting, initial=initial)
        attendees = MonthlyMeetingAttendeeFormSet(
            instance=meeting,
            prefix="attendees",
        )
        agenda_items = MonthlyMeetingAgendaItemFormSet(
            instance=meeting,
            prefix="agenda",
        )
    return {
        "meeting": meeting,
        "form": form,
        "attendee_formset": attendees,
        "agenda_formset": agenda_items,
        "is_new": is_new,
        "minutes_ai_enabled": meeting_ai_is_configured(),
    }


@login_required
def monthly_meetings(request):
    if not can(request, *MONTHLY_MEETING_ROLES):
        return forbidden(request)

    query = request.GET.get("q", "").strip()[:120]
    selected_status = request.GET.get("status", "").strip().upper()
    items = MonthlyMeeting.objects.select_related(
        "prepared_by", "reviewed_by", "finalized_by"
    ).prefetch_related("attendees", "agenda_items")
    if selected_status in dict(MonthlyMeeting.STATUS_CHOICES):
        items = items.filter(status=selected_status)
    else:
        selected_status = ""
    if query:
        items = items.filter(
            Q(venue__icontains=query)
            | Q(presiding_officer__icontains=query)
            | Q(secretary_name__icontains=query)
            | Q(attendees__full_name__icontains=query)
            | Q(agenda_items__title__icontains=query)
        ).distinct()

    paginator = Paginator(items.order_by("-meeting_date", "-start_time", "-pk"), 20)
    page_obj = paginator.get_page(request.GET.get("page", 1))
    counts = {
        "all": MonthlyMeeting.objects.count(),
        "draft": MonthlyMeeting.objects.filter(status="DRAFT").count(),
        "review": MonthlyMeeting.objects.filter(status="FOR_REVIEW").count(),
        "changes": MonthlyMeeting.objects.filter(status="CHANGES_REQUESTED").count(),
        "finalized": MonthlyMeeting.objects.filter(status="FINALIZED").count(),
    }
    return render(
        request,
        "core/monthly_meetings.html",
        {
            "items": page_obj.object_list,
            "page_obj": page_obj,
            "counts": counts,
            "query": query,
            "selected_status": selected_status,
            "can_manage_meetings": can(request, *SECRETARY),
            "is_meeting_reviewer": can(request, "Punong Barangay"),
            "status_choices": MonthlyMeeting.STATUS_CHOICES,
        },
    )


@login_required
def monthly_meeting_create(request):
    if not can(request, *SECRETARY):
        return forbidden(request)
    meeting = MonthlyMeeting()
    context = _meeting_form_context(request, meeting, is_new=True)
    if request.method == "POST":
        form = context["form"]
        attendees = context["attendee_formset"]
        agenda_items = context["agenda_formset"]
        save_action = request.POST.get("save_action", "save_draft")
        valid = form.is_valid() and attendees.is_valid() and agenda_items.is_valid()
        if save_action not in {"save_draft", "send_review"}:
            form.add_error(None, "Choose Save draft or Send for review.")
            valid = False
        if valid and save_action == "send_review":
            attendee_rows = [
                row for row in attendees.cleaned_data
                if row and row.get("full_name") and not row.get("DELETE")
            ]
            agenda_rows = [
                row for row in agenda_items.cleaned_data
                if row and row.get("title") and not row.get("DELETE")
            ]
            if not attendee_rows:
                form.add_error(None, "Add at least one attendee before sending the minutes for review.")
                valid = False
            if not agenda_rows:
                form.add_error(None, "Add at least one agenda item before sending the minutes for review.")
                valid = False
        if valid:
            with transaction.atomic():
                meeting = form.save(commit=False)
                meeting.prepared_by = request.user
                meeting.secretary_name = _designated_meeting_secretary_name()
                meeting.status = "FOR_REVIEW" if save_action == "send_review" else "DRAFT"
                meeting.reviewed_by = None
                meeting.reviewed_at = None
                meeting.review_note = ""
                meeting.save()
                attendees.instance = meeting
                agenda_items.instance = meeting
                attendees.save()
                agenda_items.save()
                for order, row in enumerate(meeting.attendees.order_by("pk"), start=1):
                    if row.sort_order != order:
                        row.sort_order = order
                        row.save(update_fields=["sort_order"])
                for order, row in enumerate(meeting.agenda_items.order_by("pk"), start=1):
                    if row.sort_order != order:
                        row.sort_order = order
                        row.save(update_fields=["sort_order"])
                ai_fields = request.POST.getlist("ai_revision_fields")
                detail = "Monthly meeting minutes created."
                if ai_fields:
                    MonthlyMeetingMinutesRevision.objects.create(
                        meeting=meeting,
                        changed_by=request.user,
                        source="AI_ASSISTED",
                        snapshot_before={},
                        snapshot_after=_meeting_content_snapshot(meeting),
                    )
                    detail += " Secretary accepted an AI-assisted text revision before saving."
                log(request, "CREATE", meeting, detail)
                if save_action == "send_review":
                    notify_roles(
                        ("Punong Barangay",),
                        actor=request.user,
                        title="Monthly meeting minutes need review",
                        message=f"{meeting.get_meeting_type_display()} for {meeting.meeting_date:%B %d, %Y} is ready for review.",
                        target_url=reverse("monthly_meeting_detail", args=[meeting.pk]),
                        category="action",
                        related_object=meeting,
                    )
            messages.success(
                request,
                "Minutes sent to the Punong Barangay for review." if save_action == "send_review" else "Meeting draft saved.",
            )
            return redirect("monthly_meeting_detail", pk=meeting.pk)
        context.update({
            "form": form,
            "attendee_formset": attendees,
            "agenda_formset": agenda_items,
        })
    return render(request, "core/monthly_meeting_form.html", context)


@login_required
def monthly_meeting_edit(request, pk):
    if not can(request, *SECRETARY):
        return forbidden(request)
    meeting = get_object_or_404(MonthlyMeeting, pk=pk)
    if meeting.status in {"FOR_REVIEW", "FINALIZED"}:
        messages.warning(request, "This meeting is locked while it is under review or finalized.")
        return redirect("monthly_meeting_detail", pk=meeting.pk)

    context = _meeting_form_context(request, meeting)
    if request.method == "POST":
        form = context["form"]
        attendees = context["attendee_formset"]
        agenda_items = context["agenda_formset"]
        save_action = request.POST.get("save_action", "save_draft")
        valid = form.is_valid() and attendees.is_valid() and agenda_items.is_valid()
        if save_action not in {"save_draft", "send_review"}:
            form.add_error(None, "Choose Save draft or Send for review.")
            valid = False
        if valid and save_action == "send_review":
            attendee_rows = [
                row for row in attendees.cleaned_data
                if row and row.get("full_name") and not row.get("DELETE")
            ]
            agenda_rows = [
                row for row in agenda_items.cleaned_data
                if row and row.get("title") and not row.get("DELETE")
            ]
            if not attendee_rows:
                form.add_error(None, "Add at least one attendee before sending the minutes for review.")
                valid = False
            if not agenda_rows:
                form.add_error(None, "Add at least one agenda item before sending the minutes for review.")
                valid = False
        if valid:
            before = _meeting_content_snapshot(meeting)
            with transaction.atomic():
                meeting = form.save(commit=False)
                meeting.status = "FOR_REVIEW" if save_action == "send_review" else "DRAFT"
                meeting.review_note = "" if save_action == "send_review" else meeting.review_note
                meeting.reviewed_by = None if save_action == "send_review" else meeting.reviewed_by
                meeting.reviewed_at = None if save_action == "send_review" else meeting.reviewed_at
                meeting.save()
                attendees.instance = meeting
                agenda_items.instance = meeting
                attendees.save()
                agenda_items.save()
                for order, row in enumerate(meeting.attendees.order_by("pk"), start=1):
                    if row.sort_order != order:
                        row.sort_order = order
                        row.save(update_fields=["sort_order"])
                for order, row in enumerate(meeting.agenda_items.order_by("pk"), start=1):
                    if row.sort_order != order:
                        row.sort_order = order
                        row.save(update_fields=["sort_order"])
                after = _meeting_content_snapshot(meeting)
                ai_fields = request.POST.getlist("ai_revision_fields")
                source = "AI_ASSISTED" if ai_fields else "MANUAL"
                if before != after:
                    MonthlyMeetingMinutesRevision.objects.create(
                        meeting=meeting,
                        changed_by=request.user,
                        source=source,
                        snapshot_before=before,
                        snapshot_after=after,
                    )
                action_name = "SUBMIT_FOR_REVIEW" if save_action == "send_review" else "UPDATE"
                detail = "Monthly meeting minutes updated."
                if ai_fields:
                    detail += " Secretary accepted an AI-assisted text revision before saving."
                log(request, action_name, meeting, detail)
                if save_action == "send_review":
                    notify_roles(
                        ("Punong Barangay",),
                        actor=request.user,
                        title="Monthly meeting minutes need review",
                        message=f"{meeting.get_meeting_type_display()} for {meeting.meeting_date:%B %d, %Y} is ready for review.",
                        target_url=reverse("monthly_meeting_detail", args=[meeting.pk]),
                        category="action",
                        related_object=meeting,
                    )
            messages.success(
                request,
                "Minutes sent to the Punong Barangay for review." if save_action == "send_review" else "Meeting draft saved.",
            )
            return redirect("monthly_meeting_detail", pk=meeting.pk)
        context.update({
            "form": form,
            "attendee_formset": attendees,
            "agenda_formset": agenda_items,
        })
    return render(request, "core/monthly_meeting_form.html", context)


@login_required
def monthly_meeting_detail(request, pk):
    if not can(request, *MONTHLY_MEETING_ROLES):
        return forbidden(request)
    meeting = get_object_or_404(
        MonthlyMeeting.objects.select_related(
            "prepared_by", "reviewed_by", "finalized_by"
        ).prefetch_related(
            "attendees",
            "agenda_items",
            "minutes_revisions__changed_by",
        ),
        pk=pk,
    )
    return render(
        request,
        "core/monthly_meeting_detail.html",
        {
            "meeting": meeting,
            "can_manage_meetings": can(request, *SECRETARY),
            "is_meeting_reviewer": can(request, "Punong Barangay"),
        },
    )


@login_required
@require_POST
def monthly_meeting_review(request, pk):
    if not can(request, "Punong Barangay"):
        return forbidden(request)
    meeting = get_object_or_404(MonthlyMeeting, pk=pk)
    if meeting.status != "FOR_REVIEW":
        messages.warning(request, "Only minutes awaiting review can be finalized or returned.")
        return redirect("monthly_meeting_detail", pk=meeting.pk)
    decision = request.POST.get("decision", "").strip()
    review_note = request.POST.get("review_note", "").strip()[:2000]
    if decision == "request_changes":
        if not review_note:
            messages.error(request, "Add a short note explaining the changes needed.")
            return redirect("monthly_meeting_detail", pk=meeting.pk)
        meeting.status = "CHANGES_REQUESTED"
        meeting.review_note = review_note
        action_name = "CHANGES_REQUESTED"
    elif decision == "finalize":
        if meeting.prepared_by_id == request.user.pk:
            messages.error(request, "A different official must review and finalize these minutes.")
            return redirect("monthly_meeting_detail", pk=meeting.pk)
        meeting.status = "FINALIZED"
        meeting.review_note = review_note
        meeting.finalized_by = request.user
        meeting.finalized_at = timezone.now()
        action_name = "FINALIZED"
    else:
        messages.error(request, "Choose Finalize or Request changes.")
        return redirect("monthly_meeting_detail", pk=meeting.pk)
    meeting.reviewed_by = request.user
    meeting.reviewed_at = timezone.now()
    meeting.save(update_fields=[
        "status", "review_note", "reviewed_by", "reviewed_at",
        "finalized_by", "finalized_at", "updated_at",
    ])
    log(request, action_name, meeting, "Monthly meeting minutes reviewed by the Punong Barangay.")
    secretary_users = get_user_model().objects.filter(
        groups__name="Barangay Secretary",
        is_active=True,
    ).distinct()
    notify_users(
        secretary_users,
        actor=request.user,
        title="Monthly meeting minutes review completed",
        message=(
            f"Minutes for {meeting.meeting_date:%B %d, %Y} were finalized."
            if decision == "finalize"
            else f"Minutes for {meeting.meeting_date:%B %d, %Y} were returned with requested changes."
        ),
        target_url=reverse("monthly_meeting_detail", args=[meeting.pk]),
        category="decision",
        related_object=meeting,
    )
    messages.success(
        request,
        "Meeting minutes finalized." if decision == "finalize" else "Minutes returned to the Secretary for changes.",
    )
    return redirect("monthly_meeting_detail", pk=meeting.pk)


@login_required
def monthly_meeting_print(request, pk):
    if not can(request, *MONTHLY_MEETING_ROLES):
        return forbidden(request)
    meeting = get_object_or_404(
        MonthlyMeeting.objects.select_related("prepared_by", "reviewed_by", "finalized_by")
        .prefetch_related("attendees", "agenda_items"),
        pk=pk,
    )
    return render(
        request,
        "core/monthly_meeting_print.html",
        {
            "meeting": meeting,
            "barangay_settings": BarangaySettings.objects.filter(pk=1).first(),
        },
    )


@login_required
@require_POST
def monthly_meeting_ai_revise(request):
    if not can(request, *SECRETARY):
        return JsonResponse({"error": "You do not have permission to revise minutes."}, status=403)
    section = request.POST.get("section", "").strip()
    section_labels = {
        "opening_notes": "Opening notes",
        "discussion": "Agenda discussion summary",
        "decision": "Agenda decision or resolution",
        "adjournment_notes": "Adjournment and closing notes",
    }
    if section not in section_labels:
        return JsonResponse({"error": "Choose an editable minutes section."}, status=400)
    text_to_revise = request.POST.get("text", "")
    if not text_to_revise.strip():
        return JsonResponse({"error": "Enter text in this section before asking for a revision."}, status=400)
    meeting_id = request.POST.get("meeting_id", "").strip()
    meeting = None
    if meeting_id:
        meeting = get_object_or_404(MonthlyMeeting, pk=meeting_id)
        if meeting.status in {"FOR_REVIEW", "FINALIZED"}:
            return JsonResponse({"error": "Minutes under review or finalized cannot be revised."}, status=409)
    from .meeting_ai import MeetingAIError, revise_minutes_text
    try:
        revised_text = revise_minutes_text(
            text=text_to_revise,
            section_label=section_labels[section],
        )
    except MeetingAIError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    if meeting:
        log(request, "AI_REVISION_REQUESTED", meeting, f"AI minutes revision requested for {section_labels[section]}; no text was saved automatically.")
    return JsonResponse({"suggested_text": revised_text})
