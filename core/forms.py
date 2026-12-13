from django import forms
from django.forms import formset_factory, inlineformset_factory, modelformset_factory
from .models import (
    Resident,
    CertificateRequest,
    Incident,
    FinancialTransaction,
    CashManagement,
    BarangayCase,
    BarangaySettings,
    CaseParty,
    CaseAssignment,
    CaseHearing,
    CaseHearingAttendance,
    CaseProceeding,
    CaseSettlement,
    CaseSummons,
    CaseDocument,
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
    TreasuryYearEndClosing,
    TreasuryOpeningBalance,
    MonthlyMeeting,
    MonthlyMeetingAttendee,
    MonthlyMeetingAgendaItem,
    ResidentAccountApplication,
    BarangayIDApplication,
)
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.utils import timezone
from decimal import Decimal

User = get_user_model()
class StyledForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

class ResidentForm(StyledForm):
    PUROK_CHOICES = [
        ("", "Select Purok"),
        ("Purok 1", "Purok 1"),
        ("Purok 2", "Purok 2"),
        ("Purok 3", "Purok 3"),
        ("Purok 4", "Purok 4"),
    ]

    # Household dropdown populated from registered households
    household_no = forms.ModelChoiceField(
        queryset=Household.objects.none(),
        required=False,
        label="Household",
        empty_label="Select a registered household",
        to_field_name="household_no",
    )

    sitio_purok = forms.ChoiceField(
        choices=PUROK_CHOICES,
        required=False,
        label="Purok / Sitio",
    )

    class Meta:
        model = Resident
        fields = [
            "first_name",
            "middle_name",
            "last_name",
            "suffix",
            "birth_date",
            "sex",
            "civil_status",
            "occupation",
            "other_occupation",
            "spouse_first_name",
            "spouse_middle_name",
            "spouse_last_name",
            "spouse_birth_date",
            "spouse_occupation",
            "spouse_contact_number",
            "household_no",
            "sitio_purok",
            "address",
            "contact_number",
            "notes",
        ]

        widgets = {
            "birth_date": forms.DateInput(attrs={"type": "date"}),
            "spouse_birth_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Populate dropdown from actual registered households.
        self.fields["household_no"].queryset = (
            Household.objects.order_by("household_no")
        )

        # Dropdown for Sex
        self.fields["sex"] = forms.ChoiceField(
            choices=[
                ("", "Select Sex"),
                ("Male", "Male"),
                ("Female", "Female"),
            ],
            required=False,
            label="Sex",
        )

        # Preserve old Purok values when editing existing residents.
        current_area = getattr(self.instance, "sitio_purok", "")
        valid_areas = {value for value, label in self.PUROK_CHOICES}

        if current_area and current_area not in valid_areas:
            self.fields["sitio_purok"].choices = (
                self.PUROK_CHOICES
                + [(current_area, f"{current_area} (existing value)")]
            )

        # Dropdown styling and spouse-field organization.
        for field_name in [
            "civil_status",
            "occupation",
            "spouse_occupation",
            "spouse_contact_number",
        ]:
            if field_name in self.fields:
                self.fields[field_name].widget.attrs.setdefault(
                    "class", "form-control"
                )

        self.fields["civil_status"].choices = [
            ("", "Select Civil Status"),
            *Resident.CIVIL_STATUS_CHOICES,
        ]

        self.fields["occupation"].choices = [
            ("", "Select Occupation"),
            *Resident.OCCUPATION_CHOICES,
        ]

        self.fields["spouse_occupation"].choices = [
            ("", "Select Spouse Occupation"),
            *Resident.OCCUPATION_CHOICES,
        ]

        # Household ModelChoiceField returns a Household instance.
        if self.instance and self.instance.pk:
            self.initial["household_no"] = self.instance.household_no

    def clean_first_name(self):
        value = self.cleaned_data["first_name"].strip()

        if not value:
            raise forms.ValidationError("First name is required.")

        return value

    def clean_last_name(self):
        value = self.cleaned_data["last_name"].strip()

        if not value:
            raise forms.ValidationError("Last name is required.")

        return value

    def clean_household_no(self):
        household = self.cleaned_data.get("household_no")

        # Return the actual household number for the Resident model.
        return household.household_no if household else ""

    def clean(self):
        data = super().clean()

        first_name = data.get("first_name")
        last_name = data.get("last_name")
        birth_date = data.get("birth_date")
        civil_status = data.get("civil_status")
        occupation = data.get("occupation")

        # Require an occupation description when "Others" is selected.
        other_occupation = (
            data.get("other_occupation") or ""
        ).strip()

        if occupation == "Others" and not other_occupation:
            self.add_error(
                "other_occupation",
                "Please specify the resident's occupation.",
            )

        if occupation != "Others":
            data["other_occupation"] = ""

        # Spouse details are applicable only to Married residents.
        if civil_status == "Married":
            spouse_first = (
                data.get("spouse_first_name") or ""
            ).strip()

            spouse_last = (
                data.get("spouse_last_name") or ""
            ).strip()

            if not spouse_first:
                self.add_error(
                    "spouse_first_name",
                    "Spouse first name is required for married residents.",
                )

            if not spouse_last:
                self.add_error(
                    "spouse_last_name",
                    "Spouse last name is required for married residents.",
                )
        else:
            for field_name in [
                "spouse_first_name",
                "spouse_middle_name",
                "spouse_last_name",
                "spouse_birth_date",
                "spouse_occupation",
                "spouse_contact_number",
            ]:
                data[field_name] = None if field_name == "spouse_birth_date" else ""

        # Existing duplicate-resident validation.
        if first_name and last_name and birth_date:
            qs = Resident.objects.filter(
                first_name__iexact=first_name.strip(),
                last_name__iexact=last_name.strip(),
                birth_date=birth_date,
            )

            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)

            if qs.exists():
                raise forms.ValidationError(
                    "A resident with the same first name, last name, "
                    "and birth date already exists. Verify the record "
                    "before continuing."
                )

        return data

class CertificateForm(StyledForm):
    class Meta:
        model = CertificateRequest
        fields = ["resident","certificate_type","purpose","fee_amount","notes"]
class IncidentForm(StyledForm):
    class Meta:
        model = Incident
        fields = [
            "incident_date",
            "category",
            "location",
            "description",
            "action_taken",
            "assigned_to",
        ]
        widgets = {
            "incident_date": forms.DateTimeInput(
                attrs={"type": "datetime-local"}
            )
        }

class TransactionForm(StyledForm):
    reference_number = forms.CharField(
        label="Reference Number",
        required=False,
        disabled=True,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Automatically generated upon saving",
        }),
    )

    COLLECTION_CATEGORIES = [
        ("FUND_RAISING", "Fund Raising Funds"),
        ("DONATION", "Donations"),
        ("BARANGAY_INCOME", "Barangay Income"),
        ("COMMUNITY_CONTRIBUTION", "Community Contributions"),
        ("OTHER_COLLECTION", "Other Collections"),
    ]

    collection_category = forms.ChoiceField(
        choices=[
            ("", "Select Collection Category"),
            *COLLECTION_CATEGORIES,
        ],
        required=False,
        label="Collection Category",
    )

    class Meta:
        model = FinancialTransaction
        fields = [
            "transaction_date",
            "kind",
            "collection_category",
            "payment_source",
            "adjustment_direction",
            "adjustment_reason",
            "supporting_document",
            "description",
            "amount",
            "receipt_reference",
        ]

        widgets = {
            "transaction_date": forms.DateInput(
                attrs={"type": "date"}
            ),
            "adjustment_reason": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Explain why this adjustment is necessary.",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        self.active_year = kwargs.pop("active_year", None)
        super().__init__(*args, **kwargs)
        if self.active_year is None:
            from .fiscal_year import get_active_fiscal_year
            self.active_year = get_active_fiscal_year()

        self.fields["kind"].choices = [
            ("", "Select Transaction Type"),
            *FinancialTransaction.KIND,
        ]

        self.fields["payment_source"].choices = [
            ("", "Select Payment Source"),
            *FinancialTransaction.PAYMENT_SOURCE,
        ]

        self.fields["adjustment_direction"].choices = [
            ("", "Select Adjustment Direction"),
            *FinancialTransaction.ADJUSTMENT_DIRECTION,
        ]

        # Conditional fields are validated in clean().
        self.fields["payment_source"].required = False
        self.fields["collection_category"].required = False
        self.fields["adjustment_direction"].required = False
        self.fields["adjustment_reason"].required = False
        self.fields["supporting_document"].required = False

    def clean_transaction_date(self):
        transaction_date = self.cleaned_data["transaction_date"]
        from .fiscal_year import fiscal_year_is_closed

        if transaction_date.year != self.active_year:
            raise forms.ValidationError(
                f"Choose a date in the active fiscal year, FY {self.active_year}."
            )
        if fiscal_year_is_closed(transaction_date.year):
            raise forms.ValidationError(
                f"FY {transaction_date.year} is closed. New treasury entries "
                "cannot be added to an approved fiscal year."
            )
        return transaction_date

    def clean_amount(self):
        amount = self.cleaned_data["amount"]

        if amount <= 0:
            raise forms.ValidationError(
                "Amount must be greater than zero."
            )

        return amount

    def clean(self):
        cleaned_data = super().clean()

        kind = cleaned_data.get("kind")
        category = cleaned_data.get("collection_category")
        payment_source = cleaned_data.get("payment_source")
        adjustment_direction = cleaned_data.get("adjustment_direction")
        adjustment_reason = cleaned_data.get("adjustment_reason")
        supporting_document = cleaned_data.get("supporting_document")

        # COLLECTION VALIDATION
        if kind == "COLLECTION" and not category:
            self.add_error(
                "collection_category",
                "Please select a Collection Category."
            )

        if kind != "COLLECTION":
            cleaned_data["collection_category"] = ""

        # DISBURSEMENT VALIDATION
        if kind == "DISBURSEMENT" and not payment_source:
            self.add_error(
                "payment_source",
                "Please select whether this disbursement was paid through Cash or Bank."
            )

        if kind != "DISBURSEMENT":
            cleaned_data["payment_source"] = ""

        # ADJUSTMENT VALIDATION
        if kind == "ADJUSTMENT":

            if not adjustment_direction:
                self.add_error(
                    "adjustment_direction",
                    "Please select Increase or Decrease."
                )

            if not adjustment_reason or not adjustment_reason.strip():
                self.add_error(
                    "adjustment_reason",
                    "Please provide the reason for this adjustment."
                )

            if not supporting_document:
                self.add_error(
                    "supporting_document",
                    "Please upload a supporting document for this adjustment."
                )

        else:
            cleaned_data["adjustment_direction"] = ""
            cleaned_data["adjustment_reason"] = ""
            cleaned_data["supporting_document"] = None

        return cleaned_data

class CaseForm(StyledForm):
    class Meta:
        model = BarangayCase
        fields = [
            "case_type",
            "complaint_summary",
            "incident_date",
        ]

        widgets = {
            "case_type": forms.TextInput(attrs={
                "list": "kp-dispute-types",
                "placeholder": "e.g. Neighbor dispute, unpaid debt, property boundary",
            }),
            "complaint_summary": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": "Briefly record what the complainant says happened, when, and where.",
            }),
            "incident_date": forms.DateInput(
                attrs={"type": "date"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["case_type"].label = "Dispute or complaint type"
        self.fields["case_type"].help_text = (
            "Choose a suggestion or enter a short category."
        )
        self.fields["complaint_summary"].label = "What happened?"
        self.fields["complaint_summary"].required = True
        self.fields["complaint_summary"].help_text = (
            "Write a brief, factual account in the complainant’s own words. "
            "Do not include conclusions or confidential staff notes here."
        )
        self.fields["incident_date"].label = "Date the incident happened"
        self.fields["incident_date"].help_text = (
            "If the exact date is unknown, leave this blank and continue."
        )


class CasePartyForm(StyledForm):
    resident = forms.ModelChoiceField(
        queryset=Resident.objects.filter(status="ACTIVE").order_by(
            "last_name",
            "first_name",
        ),
        required=False,
        empty_label="Select a registered resident (optional)",
        help_text=(
            "Select an active resident, or leave blank "
            "to manually register a non-resident."
        ),
    )

    full_name = forms.CharField(
        max_length=200,
        required=False,
        label="Full name",
    )

    class Meta:
        model = CaseParty
        fields = [
            "party_type",
            "resident",
            "full_name",
            "contact_number",
            "address",
        ]

        widgets = {
            "address": forms.Textarea(attrs={"rows": 2, "placeholder": "House / purok / barangay, municipality"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["party_type"].label = "Role in the case"
        self.fields["party_type"].help_text = (
            "Choose Complainant for the person raising the issue, Respondent "
            "for the person responding, or Representative when applicable."
        )
        self.fields["full_name"].help_text = (
            "When you select a registered resident, this name is filled in automatically."
        )
        self.fields["contact_number"].label = "Contact number"
        self.fields["address"].label = "Address"

    def clean(self):
        cleaned_data = super().clean()

        resident = cleaned_data.get("resident")
        full_name = (cleaned_data.get("full_name") or "").strip()

        if resident:
            cleaned_data["full_name"] = " ".join(
                part for part in [
                    resident.first_name,
                    resident.middle_name,
                    resident.last_name,
                    resident.suffix,
                ]
                if part
            )

            if not cleaned_data.get("contact_number"):
                cleaned_data["contact_number"] = resident.contact_number

            if not cleaned_data.get("address"):
                cleaned_data["address"] = resident.address

        elif not full_name:
            raise forms.ValidationError(
                "Select a registered resident or enter the full name."
            )

        return cleaned_data

# Monthly barangay meeting minutes
class MonthlyMeetingForm(StyledForm):
    class Meta:
        model = MonthlyMeeting
        fields = [
            "meeting_type",
            "meeting_date",
            "start_time",
            "end_time",
            "venue",
            "presiding_officer",
            "opening_notes",
            "adjournment_notes",
            "next_meeting_date",
            "next_meeting_venue",
        ]
        widgets = {
            "meeting_date": forms.DateInput(attrs={"type": "date"}),
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
            "opening_notes": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "Opening, call to order, and other opening notes (optional).",
            }),
            "adjournment_notes": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "Record the adjournment time or closing notes (optional).",
            }),
            "next_meeting_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        labels = {
            "meeting_type": "Meeting type",
            "meeting_date": "Meeting date",
            "start_time": "Start time",
            "end_time": "End time (optional)",
            "venue": "Venue",
            "presiding_officer": "Presiding officer",
            "opening_notes": "Opening notes (optional)",
            "adjournment_notes": "Adjournment / closing notes (optional)",
            "next_meeting_date": "Next meeting date (optional)",
            "next_meeting_venue": "Next meeting venue (optional)",
        }
        for name, label in labels.items():
            self.fields[name].label = label
        self.fields["meeting_type"].help_text = (
            "Choose Regular monthly meeting for the scheduled monthly session."
        )
        self.fields["opening_notes"].help_text = (
            "For example: call to order, invocation, and confirmation of quorum, if recorded."
        )

    def clean(self):
        cleaned_data = super().clean()
        start_time = cleaned_data.get("start_time")
        end_time = cleaned_data.get("end_time")
        meeting_date = cleaned_data.get("meeting_date")
        next_meeting_date = cleaned_data.get("next_meeting_date")
        if start_time and end_time and end_time <= start_time:
            self.add_error("end_time", "End time must be later than the start time.")
        if meeting_date and next_meeting_date and next_meeting_date < meeting_date:
            self.add_error("next_meeting_date", "The next meeting date must be the same day or later.")
        return cleaned_data


class MonthlyMeetingAttendeeForm(StyledForm):
    class Meta:
        model = MonthlyMeetingAttendee
        fields = ["full_name", "position", "attendance_status", "notes"]
        widgets = {"notes": forms.TextInput(attrs={"placeholder": "Optional note"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["full_name"].label = "Name"
        self.fields["position"].label = "Position / role"
        self.fields["position"].required = False
        self.fields["attendance_status"].label = "Attendance"
        self.fields["notes"].label = "Note (optional)"


class MonthlyMeetingAgendaItemForm(StyledForm):
    class Meta:
        model = MonthlyMeetingAgendaItem
        fields = ["title", "discussion", "decision", "action_owner", "due_date"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Review of community projects"}),
            "discussion": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Summarize the discussion factually and briefly.",
            }),
            "decision": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "Record the decision or resolution, if any.",
            }),
            "due_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        labels = {
            "title": "Agenda item",
            "discussion": "Discussion summary",
            "decision": "Decision / resolution (optional)",
            "action_owner": "Person responsible (optional)",
            "due_date": "Target date (optional)",
        }
        for name, label in labels.items():
            self.fields[name].label = label
        self.fields["decision"].required = False
        self.fields["action_owner"].required = False
        self.fields["due_date"].required = False


MonthlyMeetingAttendeeFormSet = inlineformset_factory(
    MonthlyMeeting,
    MonthlyMeetingAttendee,
    form=MonthlyMeetingAttendeeForm,
    extra=0,
    can_delete=True,
)

MonthlyMeetingAgendaItemFormSet = inlineformset_factory(
    MonthlyMeeting,
    MonthlyMeetingAgendaItem,
    form=MonthlyMeetingAgendaItemForm,
    extra=0,
    can_delete=True,
)

# Case Party Formset
CasePartyFormSet = formset_factory(
    CasePartyForm,
    extra=2,
    can_delete=True,
)

# Replace the existing HouseholdForm in core/forms.py with this class.
# Resident and Household must already be imported in this file.

class HouseholdForm(StyledForm):
    head_name = forms.CharField(
        max_length=200,
        required=True,
        label="Household Head Name",
        widget=forms.TextInput(attrs={
            "placeholder": "Enter the full name of the household head",
            "autocomplete": "name",
        }),
    )

    class Meta:
        model = Household
        fields = [
            "household_no",
            "head_name",
            "sitio_purok",
            "address",
            "notes",
        ]

        widgets = {
            "address": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "Enter complete household address",
            }),
            "notes": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "Additional information (optional)",
            }),
        }

    def clean_household_no(self):
        value = self.cleaned_data["household_no"].strip()

        qs = Household.objects.filter(
            household_no__iexact=value
        )

        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)

        if qs.exists():
            raise forms.ValidationError(
                "A household with this number already exists."
            )

        return value

    def clean_head_name(self):
        value = " ".join(
            self.cleaned_data["head_name"].split()
        )

        if not value:
            raise forms.ValidationError(
                "Household Head Name is required."
            )

        household_no = self.cleaned_data.get("household_no")

        if household_no:
            residents = Resident.objects.filter(
                household_no__iexact=household_no
            )

            if residents.exists():
                normalized_name = value.casefold()

                matching_resident = False

                for resident in residents:
                    resident_name = " ".join(
                        part.strip()
                        for part in [
                            resident.first_name or "",
                            resident.middle_name or "",
                            resident.last_name or "",
                            resident.suffix or "",
                        ]
                        if part and part.strip()
                    )

                    if resident_name.casefold() == normalized_name:
                        matching_resident = True
                        break

                if not matching_resident:
                    raise forms.ValidationError(
                        "The household head name must match a "
                        "registered resident assigned to this household."
                    )

        return value

class HealthProfileForm(StyledForm):
    class Meta: model=HealthProfile; fields=["resident","blood_type","allergies","chronic_conditions","nutrition_status","vaccination_notes","emergency_contact"]


class ChildHealthRecordForm(StyledForm):
    class Meta:
        model = ChildHealthRecord
        fields = [
            "first_name",
            "middle_name",
            "last_name",
            "birth_date",
            "sex",
            "parent_guardian_name",
            "parent_guardian_contact",
            "place_of_birth",
            "household_no",
            "sitio_purok",
        ]
        widgets = {
            "birth_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = False
        self.fields["last_name"].required = False
        self.fields["first_name"].label = "Child's first name (if known)"
        self.fields["first_name"].help_text = (
            "A first and last name are needed to create a Resident record."
        )
        self.fields["middle_name"].label = "Middle name (optional)"
        self.fields["last_name"].label = "Child's last name (if known)"
        self.fields["birth_date"].label = "Date of birth"
        self.fields["sex"].required = False
        self.fields["sex"].label = "Sex (if known)"
        self.fields["parent_guardian_name"].label = "Parent / guardian name"
        self.fields["parent_guardian_name"].required = True
        self.fields["parent_guardian_contact"].label = "Parent / guardian contact"
        self.fields["place_of_birth"].label = "Place of birth"
        self.fields["household_no"].label = "Household number"
        self.fields["sitio_purok"].label = "Sitio / purok"

    def clean_birth_date(self):
        birth_date = self.cleaned_data["birth_date"]
        if birth_date > timezone.localdate():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        return birth_date


class ChildHealthRecordLinkForm(forms.Form):
    resident = forms.ModelChoiceField(
        queryset=Resident.objects.none(),
        label="Resident record",
        empty_label="Select a resident record",
    )

    def __init__(self, *args, child=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.child = child
        self.fields["resident"].widget.attrs.setdefault("class", "form-control")
        self.fields["resident"].queryset = Resident.objects.filter(
            status__in=["ACTIVE", "PENDING"],
            birth_date__isnull=False,
            child_health_record__isnull=True,
        ).order_by("last_name", "first_name")
        self.fields["resident"].help_text = (
            "The resident's date of birth must match this child profile. "
            "Pending records remain subject to verification."
        )

        def resident_label(resident):
            label = (
                f"{resident.first_name} {resident.last_name} "
                f"— born {resident.birth_date:%b %d, %Y}"
            )
            if resident.sitio_purok:
                label += f" — {resident.sitio_purok}"
            return label

        self.fields["resident"].label_from_instance = resident_label

    def clean_resident(self):
        resident = self.cleaned_data["resident"]
        if self.child and resident.birth_date != self.child.birth_date:
            raise forms.ValidationError(
                "Choose a resident record with the same date of birth."
            )
        return resident


class ChildGuardianLinkForm(forms.Form):
    account_application = forms.ModelChoiceField(
        queryset=ResidentAccountApplication.objects.none(),
        label="Verified resident account",
        empty_label="Select an approved resident account",
    )
    relationship = forms.ChoiceField(
        choices=ChildGuardianLink.RELATIONSHIP_CHOICES,
        label="Relationship to child",
    )
    verification_note = forms.CharField(
        label="How was the relationship verified?",
        max_length=1200,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text=(
            "Record a brief verification note, such as checking a birth record "
            "or confirming with the household. Do not enter ID numbers."
        ),
    )
    confirm_verification = forms.BooleanField(
        label="I verified this person’s identity and relationship to the child.",
        required=True,
    )

    def __init__(self, *args, child=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.child = child
        self.fields["account_application"].queryset = (
            ResidentAccountApplication.objects.filter(
                status=ResidentAccountApplication.STATUS_APPROVED,
                resident__status="ACTIVE",
                user__is_active=True,
            )
            .select_related("resident", "user")
            .order_by("resident__last_name", "resident__first_name", "user__username")
        )
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

        def account_label(application):
            resident = application.resident
            name = " ".join(
                part for part in (resident.first_name, resident.last_name) if part
            )
            return f"{name} — {application.user.get_username()}"

        self.fields["account_application"].label_from_instance = account_label


class ChildImmunizationRecordForm(StyledForm):
    class Meta:
        model = ChildImmunizationRecord
        fields = [
            "child_profile",
            "vaccine_name",
            "dose",
            "administered_date",
            "next_due_date",
            "facility",
            "notes",
        ]
        widgets = {
            "administered_date": forms.DateInput(attrs={"type": "date"}),
            "next_due_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["child_profile"].queryset = ChildHealthRecord.objects.select_related(
            "resident"
        ).order_by("last_name", "first_name", "birth_date")
        self.fields["child_profile"].label = "Child"
        self.fields["child_profile"].help_text = (
            "Includes provisional BHW child records and children linked to the resident registry."
        )
        self.fields["vaccine_name"].label = "Vaccine"
        self.fields["dose"].label = "Dose / series"
        self.fields["administered_date"].label = "Date administered"
        self.fields["next_due_date"].label = "Next due date"
        self.fields["facility"].label = "Health center / facility"
        self.fields["notes"].label = "Notes"

    def clean(self):
        cleaned_data = super().clean()
        child = cleaned_data.get("child_profile")
        administered_date = cleaned_data.get("administered_date")
        next_due_date = cleaned_data.get("next_due_date")

        if administered_date and administered_date > timezone.localdate():
            self.add_error(
                "administered_date",
                "The administration date cannot be in the future.",
            )

        if child and administered_date:
            if administered_date < child.birth_date:
                self.add_error(
                    "administered_date",
                    "The administration date cannot be before the child's birth date.",
                )
            else:
                age_at_administration = (
                    administered_date.year
                    - child.birth_date.year
                    - (
                        (administered_date.month, administered_date.day)
                        < (child.birth_date.month, child.birth_date.day)
                    )
                )
                if age_at_administration >= 18:
                    self.add_error(
                        "child_profile",
                        "Select a child who was under 18 on the administration date.",
                    )

        if (
            administered_date
            and next_due_date
            and next_due_date < administered_date
        ):
            self.add_error(
                "next_due_date",
                "The next due date cannot be before the administration date.",
            )

        return cleaned_data

class AssetForm(StyledForm):
    class Meta:
        model = AssetInventory
        fields = [
            "asset_code", "name", "category", "serial_number", "quantity",
            "unit_value", "status", "condition", "location", "custodian",
            "acquired_date", "funding_source", "supplier", "purchase_reference",
            "warranty_expiry", "notes",
        ]
        widgets = {
            "acquired_date": forms.DateInput(attrs={"type": "date"}),
            "warranty_expiry": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 4}),
        }
        help_texts = {
            "asset_code": "Use the tag or property number attached to the item.",
            "quantity": "Track individually accountable equipment as one item per record when possible. After registration, use Quantity adjustment to change this value with a history entry.",
            "unit_value": "Recorded unit acquisition cost; this is not a depreciated book value.",
            "custodian": "Person currently accountable for or using the asset. After registration, record changes through Transfer / reassignment.",
            "location": "Current storage or deployment location. After registration, record changes through Transfer / reassignment.",
            "status": "Use the asset actions for repair and disposal so status changes appear in history.",
            "condition": "Use the Condition update action after registration so changes appear in history.",
            "purchase_reference": "Purchase order, receipt, donation, or other source document number.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["status"].disabled = True
            self.fields["condition"].disabled = True
            self.fields["quantity"].disabled = True

    def clean(self):
        cleaned_data = super().clean()
        acquired_date = cleaned_data.get("acquired_date")
        warranty_expiry = cleaned_data.get("warranty_expiry")
        if acquired_date and warranty_expiry and warranty_expiry < acquired_date:
            self.add_error("warranty_expiry", "Warranty expiry cannot be before the acquisition date.")
        if (
            cleaned_data.get("status") == "DISPOSED"
            and (not self.instance.pk or self.instance.status != "DISPOSED")
        ):
            self.add_error("status", "Use the Record disposal action on the asset record so the change is logged.")
        if self.instance and self.instance.pk:
            if cleaned_data.get("location") != self.instance.location:
                self.add_error("location", "Record location changes with the Transfer / reassignment action so they appear in the history.")
            if cleaned_data.get("custodian") != self.instance.custodian:
                self.add_error("custodian", "Record custodian changes with the Transfer / reassignment action so they appear in the history.")
        return cleaned_data


class AssetActivityForm(StyledForm):
    clear_location = forms.BooleanField(required=False, label="Clear current location")
    clear_custodian = forms.BooleanField(required=False, label="Clear current custodian")

    class Meta:
        model = AssetActivity
        fields = ["event_type", "new_location", "new_custodian", "new_quantity", "condition", "details"]
        widgets = {
            "new_quantity": forms.NumberInput(attrs={"min": 0, "step": 1}),
            "details": forms.Textarea(attrs={"rows": 4}),
        }

    def clean(self):
        cleaned_data = super().clean()
        event_type = cleaned_data.get("event_type")
        if event_type == "TRANSFER" and not (
            cleaned_data.get("new_location")
            or cleaned_data.get("new_custodian")
            or cleaned_data.get("clear_location")
            or cleaned_data.get("clear_custodian")
        ):
            raise forms.ValidationError("Enter a new location or custodian, or select a clear option.")
        if event_type == "CONDITION" and not cleaned_data.get("condition"):
            self.add_error("condition", "Select the asset's current condition.")
        if event_type == "QUANTITY" and cleaned_data.get("new_quantity") is None:
            self.add_error("new_quantity", "Enter the corrected quantity.")
        return cleaned_data


class AssetInventoryCountForm(StyledForm):
    class Meta:
        model = AssetInventoryCount
        fields = ["title", "count_date", "notes"]
        widgets = {
            "count_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }


class AssetInventoryCountItemForm(StyledForm):
    class Meta:
        model = AssetInventoryCountItem
        fields = ["counted_quantity", "found_location", "found_condition", "notes"]
        widgets = {
            "counted_quantity": forms.NumberInput(attrs={"min": 0, "step": 1}),
            "notes": forms.TextInput(attrs={"maxlength": 500}),
        }

    def clean(self):
        cleaned_data = super().clean()
        counted_quantity = cleaned_data.get("counted_quantity")
        if counted_quantity is None:
            return cleaned_data
        if counted_quantity > 0:
            if not cleaned_data.get("found_location", "").strip():
                self.add_error("found_location", "Enter where the asset was physically found.")
            if not cleaned_data.get("found_condition"):
                self.add_error("found_condition", "Record the condition found.")
        elif not cleaned_data.get("notes", "").strip():
            self.add_error("notes", "Explain why this asset could not be found.")
        return cleaned_data


AssetInventoryCountItemFormSet = modelformset_factory(
    AssetInventoryCountItem,
    form=AssetInventoryCountItemForm,
    extra=0,
    can_delete=False,
)

class AnnouncementForm(StyledForm):
    MAX_ATTACHMENT_SIZE = 10 * 1024 * 1024
    ALLOWED_ATTACHMENT_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "webp"}

    class Meta:
        model = Announcement
        fields = [
            "title",
            "body",
            "title_bisaya",
            "body_bisaya",
            "category",
            "priority",
            "is_pinned",
            "venue",
            "contact_person",
            "contact_number",
            "attachment",
            "publish_from",
            "publish_until",
        ]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 7}),
            "body_bisaya": forms.Textarea(attrs={"rows": 6}),
            "publish_from": forms.DateTimeInput(
                attrs={
                    "type": "datetime-local",
                    "class": "announcement-datetime",
                },
                format="%Y-%m-%dT%H:%M",
            ),
            "attachment": forms.FileInput(
                attrs={"accept": ".pdf,.png,.jpg,.jpeg,.webp"}
            ),
            "publish_until": forms.DateTimeInput(
                attrs={
                    "type": "datetime-local",
                    "class": "announcement-datetime",
                },
                format="%Y-%m-%dT%H:%M",
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["title"].label = "Announcement title (English)"
        self.fields["body"].label = "Announcement message (English)"
        self.fields["title_bisaya"].label = "Bisaya title (optional)"
        self.fields["body_bisaya"].label = "Bisaya message (optional)"
        self.fields["body_bisaya"].help_text = (
            "Enter a reviewed Bisaya translation if available. Residents can "
            "switch languages on the public portal."
        )
        self.fields["category"].label = "Category"
        self.fields["priority"].label = "Priority"
        self.fields["is_pinned"].label = "Pin this announcement"
        self.fields["venue"].label = "Venue or location (optional)"
        self.fields["contact_person"].label = "Contact person (optional)"
        self.fields["contact_number"].label = "Contact number (optional)"
        self.fields["attachment"].label = "Public attachment (optional)"
        self.fields["attachment"].help_text = (
            "Allowed: PDF or image (JPG, PNG, WEBP), up to 10 MB."
        )
        self.fields["publish_from"].label = "Publish from (optional)"
        self.fields["publish_until"].label = "Stop showing after (optional)"

    def clean(self):
        cleaned_data = super().clean()

        publish_from = cleaned_data.get("publish_from")
        publish_until = cleaned_data.get("publish_until")

        if publish_from and publish_until:
            if publish_until < publish_from:
                self.add_error(
                    "publish_until",
                    "Publish Until must be later than Publish From."
                )

        return cleaned_data

    def clean_attachment(self):
        attachment = self.cleaned_data.get("attachment")
        if not attachment:
            return attachment

        extension = attachment.name.rsplit(".", 1)[-1].lower() if "." in attachment.name else ""
        if extension not in self.ALLOWED_ATTACHMENT_EXTENSIONS:
            raise forms.ValidationError(
                "Upload a PDF or image file (JPG, PNG, or WEBP)."
            )
        if attachment.size > self.MAX_ATTACHMENT_SIZE:
            raise forms.ValidationError("The attachment must be 10 MB or smaller.")
        return attachment

class PublicTicketForm(StyledForm):
    class Meta: model=PublicIncidentTicket; fields=["reporter_name","contact_number","category","location","description"]

class UserRegistryCreateForm(forms.Form):
    username = forms.CharField(max_length=150)
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)
    role = forms.ModelChoiceField(queryset=Group.objects.none())
    password = forms.CharField(
        widget=forms.PasswordInput,
        min_length=8,
        label="Temporary password",
    )
    is_active = forms.BooleanField(required=False, initial=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].queryset = Group.objects.order_by("name")

        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean_username(self):
        username = self.cleaned_data["username"].strip()

        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(
                "A user with this username already exists."
            )

        return username

class UserRegistryEditForm(forms.Form):
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)
    role = forms.ModelChoiceField(queryset=Group.objects.none())
    is_active = forms.BooleanField(required=False)
    new_password = forms.CharField(
        required=False,
        min_length=8,
        widget=forms.PasswordInput,
        label="New password (leave blank to keep current password)",
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["role"].queryset = Group.objects.order_by("name")

        if user is not None and not self.is_bound:
            current_role = user.groups.first()
            self.initial.update({
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
                "role": current_role.pk if current_role else None,
                "is_active": user.is_active,
            })

        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean_role(self):
        role = self.cleaned_data["role"]

        if self.user is not None and self.user.is_superuser:
            raise forms.ValidationError(
                "Superuser accounts must be managed through the protected "
                "Django administration interface."
            )

        return role

User = get_user_model()

class ResidentAccountRegistrationForm(forms.Form):

    # ==============================
    # RESIDENT'S PERSONAL DETAILS
    # ==============================

    first_name = forms.CharField(
        max_length=150,
        label="First Name",
    )

    middle_name = forms.CharField(
        max_length=150,
        label="Middle Name",
        required=False,
    )

    last_name = forms.CharField(
        max_length=150,
        label="Last Name",
    )

    suffix = forms.CharField(
        max_length=20,
        label="Suffix (Jr., Sr., III)",
        required=False,
    )

    birth_date = forms.DateField(
        label="Date of Birth",
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    sex = forms.ChoiceField(
        label="Sex",
        choices=[
            ("", "Select Sex"),
            ("Male", "Male"),
            ("Female", "Female"),
        ],
    )

    civil_status = forms.ChoiceField(
        label="Civil Status",
        choices=Resident.CIVIL_STATUS_CHOICES,
    )

    # ==============================
    # CONTACT AND ADDRESS
    # ==============================

    contact_number = forms.CharField(
        max_length=30,
        label="Contact Number",
    )

    address = forms.CharField(
        label="Complete Address",
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    sitio_purok = forms.ChoiceField(
        label="Sitio / Purok",
        choices=[
            ("", "Select Sitio / Purok"),
            ("Purok 1", "Purok 1"),
            ("Purok 2", "Purok 2"),
            ("Purok 3", "Purok 3"),
            ("Purok 4", "Purok 4"),
        ],
        required=False,
    )


    household_no = forms.ChoiceField(
        choices=[("", "Select Household")],
        required=False,
        widget=forms.Select(attrs={
            "class": "form-control",
        }),
    )


    # ==============================
    # OCCUPATION
    # ==============================

    occupation = forms.ChoiceField(
        label="Occupation",
        choices=Resident.OCCUPATION_CHOICES,
    )

    other_occupation = forms.CharField(
        max_length=150,
        label="Specify Other Occupation",
        required=False,
    )

    # ==============================
    # SPOUSE INFORMATION
    # ==============================

    spouse_first_name = forms.CharField(
        max_length=150,
        label="Spouse First Name",
        required=False,
    )

    spouse_middle_name = forms.CharField(
        max_length=150,
        label="Spouse Middle Name",
        required=False,
    )

    spouse_last_name = forms.CharField(
        max_length=150,
        label="Spouse Last Name",
        required=False,
    )

    spouse_birth_date = forms.DateField(
        label="Spouse Date of Birth",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    spouse_occupation = forms.CharField(
        max_length=100,
        label="Spouse Occupation",
        required=False,
    )

    spouse_contact_number = forms.CharField(
        max_length=30,
        label="Spouse Contact Number",
        required=False,
    )

    # ==============================
    # ACCOUNT INFORMATION
    # ==============================

    email = forms.EmailField(
        required=False,
        label="Email Address",
    )

    username = forms.CharField(
        max_length=150,
        label="Username",
        help_text="Choose a unique username.",
    )

    password = forms.CharField(
        min_length=8,
        label="Password",
        widget=forms.PasswordInput,
    )

    confirm_password = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput,
    )

    # ==============================
    # FORM INITIALIZATION
    # ==============================

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["household_no"].choices = [
            ("", "Select Household")
        ] + [
            (household.household_no, household.household_no)
            for household in Household.objects.all().order_by("household_no")
        ]

        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class", "form-control"
            )

    # ==============================
    # USERNAME VALIDATION
    # ==============================

    def clean_username(self):
        username = self.cleaned_data["username"].strip()

        if User.objects.filter(
            username__iexact=username
        ).exists():
            raise forms.ValidationError(
                "This username is already taken."
            )

        return username

    # ==============================
    # FORM VALIDATION
    # ==============================

    def clean(self):
        cleaned_data = super().clean()

        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get(
            "confirm_password"
        )

        civil_status = cleaned_data.get("civil_status")
        occupation = cleaned_data.get("occupation")

        spouse_first_name = cleaned_data.get(
            "spouse_first_name"
        )
        spouse_last_name = cleaned_data.get(
            "spouse_last_name"
        )

        other_occupation = cleaned_data.get(
            "other_occupation"
        )

        # Password confirmation
        if (
            password
            and confirm_password
            and password != confirm_password
        ):
            self.add_error(
                "confirm_password",
                "The passwords do not match.",
            )

        # Married residents must provide spouse names
        if civil_status == "Married":
            if not spouse_first_name:
                self.add_error(
                    "spouse_first_name",
                    "Spouse first name is required for married residents.",
                )

            if not spouse_last_name:
                self.add_error(
                    "spouse_last_name",
                    "Spouse last name is required for married residents.",
                )

        # Other occupation validation
        if occupation == "Others" and not other_occupation:
            self.add_error(
                "other_occupation",
                "Please specify your occupation.",
            )

        # Clear spouse details for non-married residents
        if civil_status and civil_status != "Married":
            cleaned_data["spouse_first_name"] = ""
            cleaned_data["spouse_middle_name"] = ""
            cleaned_data["spouse_last_name"] = ""
            cleaned_data["spouse_birth_date"] = None
            cleaned_data["spouse_occupation"] = ""
            cleaned_data["spouse_contact_number"] = ""

        return cleaned_data

class ResidentCertificateRequestForm(forms.ModelForm):
    class Meta:
        model = CertificateRequest
        fields = [
            "certificate_type",
            "purpose",
        ]
        widgets = {
            "purpose": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Explain why you need this certificate.",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")


class BarangayIDRequestForm(forms.Form):
    request_type = forms.ChoiceField(label="Request type")
    reason = forms.CharField(
        label="Reason for renewal or replacement",
        required=False,
        max_length=600,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "For example: current ID has expired, or card was lost / damaged.",
            }
        ),
        help_text="Required for renewal and replacement requests. Do not include sensitive ID numbers.",
    )

    def __init__(self, *args, current_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_id = current_id
        if not current_id:
            choices = [BarangayIDApplication.REQUEST_TYPES[0]]
        elif (
            current_id.valid_until
            and current_id.valid_until < timezone.localdate()
        ):
            choices = [
                ("RENEWAL", "Renewal of expired Barangay ID"),
            ]
        else:
            choices = [
                ("RENEWAL", "Renewal"),
                ("REPLACEMENT", "Replacement - lost or damaged ID"),
            ]
        self.fields["request_type"].choices = choices
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean(self):
        cleaned_data = super().clean()
        request_type = cleaned_data.get("request_type")
        reason = (cleaned_data.get("reason") or "").strip()
        if request_type in {"RENEWAL", "REPLACEMENT"} and not reason:
            self.add_error(
                "reason",
                "Explain why you are requesting a renewal or replacement.",
            )
        cleaned_data["reason"] = reason
        return cleaned_data


class WalkInServiceRequestForm(forms.Form):
    service = forms.ChoiceField(
        label="Service requested",
        choices=[
            ("CERTIFICATE", "Barangay certificate"),
            ("BARANGAY_ID", "Barangay ID"),
        ],
        initial="CERTIFICATE",
    )
    resident_id = forms.IntegerField(required=False, widget=forms.HiddenInput())
    register_new_resident = forms.BooleanField(required=False, widget=forms.HiddenInput())

    first_name = forms.CharField(required=False, max_length=100, label="First name")
    middle_name = forms.CharField(required=False, max_length=100, label="Middle name")
    last_name = forms.CharField(required=False, max_length=100, label="Last name")
    suffix = forms.CharField(required=False, max_length=20, label="Suffix")
    birth_date = forms.DateField(
        required=False,
        label="Date of birth",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    sex = forms.ChoiceField(
        required=False,
        label="Sex",
        choices=[("", "Select"), *Resident.SEX_CHOICES],
    )
    sitio_purok = forms.CharField(
        required=False,
        max_length=120,
        label="Sitio / Purok",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Purok 1"}),
    )
    address = forms.CharField(
        required=False,
        label="Complete address",
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    contact_number = forms.CharField(
        required=False,
        max_length=30,
        label="Contact number (optional)",
    )

    certificate_type = forms.ChoiceField(
        required=False,
        label="Certificate type",
        choices=[("", "Choose a certificate"), *CertificateRequest.TYPES],
    )
    purpose = forms.CharField(
        required=False,
        max_length=250,
        label="Purpose",
        widget=forms.TextInput(attrs={"placeholder": "Why is the certificate needed?"}),
    )
    request_type = forms.ChoiceField(
        required=False,
        label="ID request type",
        choices=[("", "Choose request type"), *BarangayIDApplication.REQUEST_TYPES],
    )
    id_reason = forms.CharField(
        required=False,
        max_length=600,
        label="Reason for renewal or replacement",
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    notes = forms.CharField(
        required=False,
        label="Staff note (optional)",
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean(self):
        cleaned_data = super().clean()
        resident_id = cleaned_data.get("resident_id")
        register_new = cleaned_data.get("register_new_resident")

        if resident_id and register_new:
            self.add_error(None, "Choose an existing resident or register a new one, not both.")
        elif not resident_id and not register_new:
            self.add_error("resident_id", "Search for and select a resident, or choose Register new resident.")

        if register_new:
            if not cleaned_data.get("first_name"):
                self.add_error("first_name", "Enter the resident's first name.")
            if not cleaned_data.get("last_name"):
                self.add_error("last_name", "Enter the resident's last name.")
            if not cleaned_data.get("address"):
                self.add_error("address", "Enter an address so the Barangay can verify residency.")

            birth_date = cleaned_data.get("birth_date")
            if birth_date and birth_date > timezone.localdate():
                self.add_error("birth_date", "Date of birth cannot be in the future.")
            if (
                birth_date
                and cleaned_data.get("first_name")
                and cleaned_data.get("last_name")
                and Resident.objects.filter(
                    first_name__iexact=cleaned_data["first_name"].strip(),
                    last_name__iexact=cleaned_data["last_name"].strip(),
                    birth_date=birth_date,
                ).exists()
            ):
                self.add_error(
                    "birth_date",
                    "A resident with this name and birth date is already recorded. Search for and select that record.",
                )

        service = cleaned_data.get("service")
        if service == "CERTIFICATE":
            if not cleaned_data.get("certificate_type"):
                self.add_error("certificate_type", "Choose the certificate to prepare.")
            if not cleaned_data.get("purpose"):
                self.add_error("purpose", "Enter the purpose of the certificate.")
        elif service == "BARANGAY_ID":
            request_type = cleaned_data.get("request_type")
            if not request_type:
                self.add_error("request_type", "Choose the ID request type.")
            if request_type in {"RENEWAL", "REPLACEMENT"} and not cleaned_data.get("id_reason", "").strip():
                self.add_error("id_reason", "Enter the reason for renewal or replacement.")
            cleaned_data["id_reason"] = (cleaned_data.get("id_reason") or "").strip()

        return cleaned_data


class BarangayIDIssueForm(forms.Form):
    valid_until = forms.DateField(
        label="Valid until (optional)",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        help_text="Leave blank when the barangay does not set an expiry date.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["valid_until"].widget.attrs.setdefault("class", "form-control")

    def clean_valid_until(self):
        valid_until = self.cleaned_data.get("valid_until")
        if valid_until and valid_until < timezone.localdate():
            raise forms.ValidationError("The ID expiry date cannot be in the past.")
        return valid_until

class CaseAssignmentForm(forms.ModelForm):
    class Meta:
        model = CaseAssignment
        fields = [
            "assigned_to",
            "assignment_role",
            "notes",
        ]

        widgets = {
            "notes": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Optional assignment remarks",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assigned_to"].queryset = User.objects.filter(
            is_active=True,
            groups__name__in=[
                "Punong Barangay",
                "Lupon Personnel",
            ],
        ).distinct().order_by(
            "first_name",
            "last_name",
            "username",
        )
        self.fields["assigned_to"].label = "Kapitan / Lupon Personnel"
        self.fields["assigned_to"].empty_label = "Select Kapitan or Lupon Personnel"


        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class",
                "form-control",
            )

class CaseHearingForm(forms.ModelForm):
    class Meta:
        model = CaseHearing
        fields = [
            "hearing_type",
            "scheduled_at",
            "location",
            "notes",
        ]

        widgets = {
            "scheduled_at": forms.DateTimeInput(
                attrs={"type": "datetime-local", "class": "form-control"}
            ),
            "location": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. Barangay Hall",
                }
            ),
            "notes": forms.Textarea(
                attrs={
                    "rows": 3,
                    "class": "form-control",
                    "placeholder": "Additional hearing details",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["hearing_type"].label = "KP session type"
        self.fields["hearing_type"].choices = [
            (
                value,
                CaseHearing.HEARING_TYPE_LABELS.get(value, label),
            )
            for value, label in self.fields["hearing_type"].choices
        ]
        self.fields["hearing_type"].help_text = (
            "Mediation (Pagpataliwala) is led by the Punong Barangay. If it does "
            "not settle the dispute, conciliation (Pakig-uli) is handled by the "
            "Pangkat ng Tagapagkasundo. Conference (Komperensya) is for other "
            "case meetings when appropriate."
        )
        self.fields["scheduled_at"].label = "Session date and time"
        self.fields["location"].label = "Venue"
        self.fields["notes"].label = "Session notes (optional)"

        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")


class CaseHearingUpdateForm(forms.ModelForm):
    class Meta:
        model = CaseHearing
        fields = ["status", "postponement_reason"]
        widgets = {
            "status": forms.Select(attrs={"class": "form-control"}),
            "postponement_reason": forms.Textarea(
                attrs={
                    "rows": 3,
                    "class": "form-control",
                    "placeholder": "Required when the hearing is postponed",
                }
            ),
        }

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("status") == "POSTPONED" and not cleaned_data.get(
            "postponement_reason", ""
        ).strip():
            self.add_error(
                "postponement_reason",
                "Provide the reason for postponing this hearing.",
            )
        return cleaned_data


class CaseHearingAttendanceForm(forms.ModelForm):
    class Meta:
        model = CaseHearingAttendance
        fields = ["status", "notes"]
        widgets = {
            "status": forms.Select(attrs={"class": "form-control"}),
            "notes": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Optional note"}
            ),
        }


CaseHearingAttendanceFormSet = modelformset_factory(
    CaseHearingAttendance,
    form=CaseHearingAttendanceForm,
    extra=0,
    can_delete=False,
)


class CaseSummonsPrepareForm(forms.Form):
    respondent = forms.ModelChoiceField(
        queryset=CaseParty.objects.none(),
        label="Respondent to be summoned",
        empty_label="Select respondent",
    )
    hearing = forms.ModelChoiceField(
        queryset=CaseHearing.objects.none(),
        label="Scheduled hearing",
        empty_label="Select scheduled hearing",
    )

    def __init__(self, *args, case, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["respondent"].queryset = case.parties.filter(
            party_type="RESPONDENT"
        ).order_by("-is_primary", "full_name")
        self.fields["hearing"].queryset = case.hearings.filter(
            status="SCHEDULED",
            scheduled_at__gte=timezone.now(),
        ).order_by("scheduled_at")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class CaseSummonsServiceForm(forms.ModelForm):
    class Meta:
        model = CaseSummons
        fields = [
            "service_status",
            "served_at",
            "service_method",
            "served_by_name",
            "service_notes",
            "return_filed_at",
            "return_notes",
        ]
        widgets = {
            "service_status": forms.Select(attrs={"class": "form-control"}),
            "served_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={"type": "datetime-local", "class": "form-control"},
            ),
            "service_method": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Personal service, etc."}
            ),
            "served_by_name": forms.TextInput(attrs={"class": "form-control"}),
            "service_notes": forms.Textarea(
                attrs={"rows": 3, "class": "form-control"}
            ),
            "return_filed_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={"type": "datetime-local", "class": "form-control"},
            ),
            "return_notes": forms.Textarea(
                attrs={"rows": 3, "class": "form-control"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in ("served_at", "return_filed_at"):
            self.fields[field_name].input_formats = [
                "%Y-%m-%dT%H:%M",
                "%Y-%m-%dT%H:%M:%S",
            ]

    def clean(self):
        cleaned_data = super().clean()
        status = cleaned_data.get("service_status")
        if status in {"SERVED", "FAILED"} and not cleaned_data.get("served_at"):
            self.add_error("served_at", "Enter when service was attempted.")
        if status in {"SERVED", "FAILED"} and not cleaned_data.get(
            "served_by_name", ""
        ).strip():
            self.add_error("served_by_name", "Enter the serving officer's name.")
        if cleaned_data.get("return_notes") and not cleaned_data.get(
            "return_filed_at"
        ):
            self.add_error(
                "return_filed_at",
                "Enter the date and time the officer's return was filed.",
            )
        if cleaned_data.get("return_filed_at") and status == "PENDING":
            self.add_error(
                "service_status",
                "Record the service result before filing the officer's return.",
            )
        return cleaned_data

class CaseProceedingForm(forms.ModelForm):
    class Meta:
        model = CaseProceeding
        fields = [
            "hearing",
            "title",
            "minutes",
            "action_taken",
        ]

        widgets = {
            "hearing": forms.Select(
                attrs={"class": "form-control"}
            ),
            "title": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. Mediation (Pagpataliwala) Session 1",
                }
            ),
            "minutes": forms.Textarea(
                attrs={
                    "rows": 5,
                    "class": "form-control",
                    "placeholder": "Record the discussion and proceedings...",
                }
            ),
            "action_taken": forms.Textarea(
                attrs={
                    "rows": 4,
                    "class": "form-control",
                    "placeholder": "Record decisions or actions taken...",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class", "form-control"
            )

class CaseSettlementForm(forms.ModelForm):
    class Meta:
        model = CaseSettlement
        fields = [
            "outcome",
            "agreement_details",
            "settlement_date",
            "compliance_deadline",
            "notes",
        ]

        widgets = {
            "outcome": forms.Select(
                attrs={"class": "form-control"}
            ),
            "agreement_details": forms.Textarea(
                attrs={
                    "rows": 5,
                    "class": "form-control",
                    "placeholder": "Enter the settlement agreement details...",
                }
            ),
            "settlement_date": forms.DateInput(
                attrs={
                    "type": "date",
                    "class": "form-control",
                }
            ),
            "compliance_deadline": forms.DateInput(
                attrs={
                    "type": "date",
                    "class": "form-control",
                }
            ),
            "notes": forms.Textarea(
                attrs={
                    "rows": 3,
                    "class": "form-control",
                    "placeholder": "Additional settlement remarks...",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class", "form-control"
            )


class CaseSettlementComplianceForm(forms.ModelForm):
    class Meta:
        model = CaseSettlement
        fields = ["compliance_status", "compliance_notes"]
        widgets = {
            "compliance_status": forms.Select(attrs={"class": "form-control"}),
            "compliance_notes": forms.Textarea(
                attrs={
                    "rows": 4,
                    "class": "form-control",
                    "placeholder": "Record follow-up, payment, or compliance details",
                }
            ),
        }

    def clean_compliance_status(self):
        status = self.cleaned_data["compliance_status"]
        if self.instance.outcome != "SETTLED" and status != "NOT_APPLICABLE":
            raise forms.ValidationError(
                "Only settled agreements can have a compliance status."
            )
        return status

class CaseDocumentForm(forms.ModelForm):
    class Meta:
        model = CaseDocument
        fields = [
            "title",
            "description",
            "file",
        ]

        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. Complaint Affidavit",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 3,
                    "class": "form-control",
                    "placeholder": "Describe the uploaded document...",
                }
            ),
            "file": forms.ClearableFileInput(
                attrs={"class": "form-control"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class", "form-control"
            )

class ConfidentialCaseNotesForm(forms.ModelForm):
    class Meta:
        model = BarangayCase
        fields = ["confidential_notes"]
        widgets = {
            "confidential_notes": forms.Textarea(
                attrs={
                    "rows": 8,
                    "class": "form-control",
                    "placeholder": (
                        "Enter confidential observations, "
                        "mediation details, and internal remarks..."
                    ),
                }
            ),
        }
        labels = {
            "confidential_notes": "Confidential Case Notes",
        }


class CashManagementForm(StyledForm):
    class Meta:
        model = CashManagement
        fields = [
            "transaction_date",
            "transaction_type",
            "description",
            "amount",
            "reference_number_external",
            "supporting_document",
        ]

        widgets = {
            "transaction_date": forms.DateInput(
                attrs={"type": "date"}
            ),
            "reference_number_external": forms.TextInput(
                attrs={
                    "placeholder": "Optional bank or receipt reference number"
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Enter details about the deposit or deduction..."
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        self.active_year = kwargs.pop("active_year", None)
        super().__init__(*args, **kwargs)
        if self.active_year is None:
            from .fiscal_year import get_active_fiscal_year
            self.active_year = get_active_fiscal_year()

    def clean_transaction_date(self):
        transaction_date = self.cleaned_data["transaction_date"]
        from .fiscal_year import fiscal_year_is_closed

        if transaction_date.year != self.active_year:
            raise forms.ValidationError(
                f"Choose a date in the active fiscal year, FY {self.active_year}."
            )
        if fiscal_year_is_closed(transaction_date.year):
            raise forms.ValidationError(
                f"FY {transaction_date.year} is closed. New treasury entries "
                "cannot be added to an approved fiscal year."
            )
        return transaction_date

    def clean_amount(self):
        amount = self.cleaned_data["amount"]

        if amount <= 0:
            raise forms.ValidationError(
                "Amount must be greater than zero."
            )

        return amount

class BarangaySettingsForm(StyledForm):
    class Meta:
        model = BarangaySettings
        fields = [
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
        ]

        widgets = {
            "office_address": forms.Textarea(
                attrs={"rows": 3}
            ),
            "barangay_seal": forms.ClearableFileInput(),
            "login_background": forms.ClearableFileInput(),
            "registration_background": forms.ClearableFileInput(),
        }

        labels = {
            "active_fiscal_year": "Active Fiscal Year",
            "barangay_name": "Official Barangay Name",
            "municipality": "Municipality / City",
            "province": "Province",
            "region": "Region",
            "office_address": "Official Office Address",
            "contact_number": "Office Contact Number",
            "official_email": "Official Email Address",
            "punong_barangay_name": "Punong Barangay",
            "barangay_seal": "Official Barangay Seal",
            "login_background": "Login Page Background",
            "registration_background": "Resident Registration Background",
        }


class TreasuryYearEndClosingForm(StyledForm):
    class Meta:
        model = TreasuryYearEndClosing

        fields = [
            "fiscal_year",
            "beginning_cash_on_hand",
            "remarks",
        ]

        widgets = {
            "fiscal_year": forms.NumberInput(
                attrs={
                    "min": 2000,
                    "max": 2100,
                }
            ),
            "remarks": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": (
                        "Enter reconciliation notes, "
                        "observations, or explanations."
                    ),
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        active_year = kwargs.pop("active_year", None)

        super().__init__(*args, **kwargs)

        if active_year is None:
            from .fiscal_year import get_active_fiscal_year
            active_year = get_active_fiscal_year()

        # AUTOMATIC FISCAL YEAR
        self.fields["fiscal_year"].initial = active_year
        self.fields["fiscal_year"].disabled = True
        self.fields["fiscal_year"].help_text = (
            "Automatically assigned from the active fiscal year."
        )

        # AUTOMATIC BEGINNING CASH ON HAND
        opening_record = TreasuryOpeningBalance.objects.filter(
            fiscal_year=active_year
        ).first()

        previous_closing = TreasuryYearEndClosing.objects.filter(
            fiscal_year=active_year - 1,
            status="APPROVED",
        ).first()

        if opening_record:
            beginning_cash = opening_record.beginning_cash_on_hand

            self.fields["beginning_cash_on_hand"].help_text = (
                f"Retrieved from the official opening balance "
                f"for FY {active_year}."
            )

        elif previous_closing:
            beginning_cash = previous_closing.ending_cash_on_hand

            self.fields["beginning_cash_on_hand"].help_text = (
                f"Automatically carried forward from "
                f"approved FY {active_year - 1}."
            )

        else:
            beginning_cash = Decimal("0.00")

            self.fields["beginning_cash_on_hand"].help_text = (
                "No official opening balance or previous approved "
                "closing was found. Please establish the official "
                "opening balance before proceeding."
            )

        self.fields["beginning_cash_on_hand"].initial = beginning_cash
        self.fields["beginning_cash_on_hand"].disabled = True

    def clean_fiscal_year(self):
        fiscal_year = self.cleaned_data["fiscal_year"]

        if not 2000 <= fiscal_year <= 2100:
            raise forms.ValidationError(
                "Please enter a valid fiscal year."
            )

        if TreasuryYearEndClosing.objects.filter(
            fiscal_year=fiscal_year
        ).exists():
            raise forms.ValidationError(
                "A Year-End Closing record already exists "
                "for this fiscal year."
            )

        return fiscal_year
