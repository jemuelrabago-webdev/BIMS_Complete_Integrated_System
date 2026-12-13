import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

class Resident(TimeStampedModel):
    STATUS = [
        ("PENDING", "Pending review"),
        ("ACTIVE", "Active/verified"),
        ("INACTIVE", "Inactive"),
        ("ARCHIVED", "Archived"),
    ]

    SEX_CHOICES = [
        ("Male", "Male"),
        ("Female", "Female"),
    ]

    CIVIL_STATUS_CHOICES = [
        ("Single", "Single"),
        ("Married", "Married"),
        ("Widowed", "Widowed"),
        ("Divorced", "Divorced"),
        ("Separated", "Separated"),
    ]

    OCCUPATION_CHOICES = [
        ("Government Employee", "Government Employee"),
        ("Private Employee", "Private Employee"),
        ("Self-Employed", "Self-Employed"),
        ("Business Owner", "Business Owner"),
        ("Farmer", "Farmer"),
        ("Fisherman", "Fisherman"),
        ("OFW", "OFW"),
        ("Unemployed", "Unemployed"),
        ("Student", "Student"),
        ("Retired", "Retired"),
        ("Others", "Others"),
    ]

    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100)
    suffix = models.CharField(max_length=20, blank=True)

    birth_date = models.DateField(null=True, blank=True)

    sex = models.CharField(
        max_length=10,
        choices=SEX_CHOICES,
        blank=True,
    )

    civil_status = models.CharField(
        max_length=20,
        choices=CIVIL_STATUS_CHOICES,
        blank=True,
    )

    occupation = models.CharField(
        max_length=100,
        choices=OCCUPATION_CHOICES,
        blank=True,
    )

    other_occupation = models.CharField(
        max_length=150,
        blank=True,
    )

    # Spouse information (applicable only when Married)
    spouse_first_name = models.CharField(
        max_length=100,
        blank=True,
    )

    spouse_middle_name = models.CharField(
        max_length=100,
        blank=True,
    )

    spouse_last_name = models.CharField(
        max_length=100,
        blank=True,
    )

    spouse_birth_date = models.DateField(
        null=True,
        blank=True,
    )

    spouse_occupation = models.CharField(
        max_length=100,
        blank=True,
    )

    spouse_contact_number = models.CharField(
        max_length=30,
        blank=True,
    )

    household_no = models.CharField(
        max_length=40,
        blank=True,
    )

    sitio_purok = models.CharField(
        max_length=120,
        blank=True,
    )

    address = models.TextField(blank=True)
    contact_number = models.CharField(max_length=30, blank=True)

    status = models.CharField(
        max_length=12,
        choices=STATUS,
        default="PENDING",
    )

    notes = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="resident_entries",
    )

    @property
    def age(self):
        if not self.birth_date:
            return None

        today = timezone.localdate()

        return (
            today.year
            - self.birth_date.year
            - (
                (today.month, today.day)
                < (self.birth_date.month, self.birth_date.day)
            )
        )

    @property
    def spouse_age(self):
        if not self.spouse_birth_date:
            return None

        today = timezone.localdate()

        return (
            today.year
            - self.spouse_birth_date.year
            - (
                (today.month, today.day)
                < (
                    self.spouse_birth_date.month,
                    self.spouse_birth_date.day,
                )
            )
        )

    class Meta:
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return f"{self.last_name}, {self.first_name}"

class CertificateRequest(TimeStampedModel):
    TYPES = [
        ("RESIDENCY", "Certificate of Residency"),
        ("INDIGENCY", "Certificate of Indigency"),
        ("CLEARANCE", "Barangay Clearance"),
        ("OTHER", "Other authorized certificate"),
    ]

    STATUS = [
        ("SUBMITTED", "Submitted"),
        ("REVIEW", "Under review"),
        ("APPROVED", "Approved"),
        ("REJECTED", "Rejected"),
        ("ISSUED", "Issued"),
        ("CANCELLED", "Cancelled"),
    ]
    REQUEST_CHANNELS = [
        ("PORTAL", "Resident portal"),
        ("STAFF", "Staff entry"),
        ("WALK_IN", "Walk-in"),
        ("LEGACY", "Recorded before channel tracking"),
    ]

    resident = models.ForeignKey(
        Resident,
        on_delete=models.PROTECT,
        related_name="certificate_requests",
        null=True,
        blank=True,
    )
    certificate_type = models.CharField(max_length=20, choices=TYPES)
    purpose = models.CharField(max_length=250)
    request_channel = models.CharField(
        max_length=12,
        choices=REQUEST_CHANNELS,
        default="LEGACY",
        db_index=True,
    )
    status = models.CharField(
        max_length=12,
        choices=STATUS,
        default="SUBMITTED",
    )
    serial_number = models.CharField(
        max_length=50,
        unique=True,
        blank=True,
        null=True,
    )
    fee_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
    )
    payment_received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="certificate_payments_received",
    )

    payment_received_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    receipt_number = models.CharField(
        max_length=40,
        unique=True,
        null=True,
        blank=True,
    )
    notes = models.TextField(blank=True)
    indigency_assessment_basis = models.TextField(blank=True, default="")
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="certificate_requests",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_certificates",
    )
    issued_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.get_certificate_type_display()} - {self.resident}"

    def issue(self, user):
        if self.status != "APPROVED":
            raise ValueError("Only approved certificate requests may be issued.")

        self.status = "ISSUED"
        self.issued_at = timezone.now()

        if not self.serial_number:
            self.serial_number = f"BIMS-{self.issued_at:%Y%m%d}-{self.pk:06d}"

        self.save()

        AuditLog.objects.create(
            actor=user,
            action="ISSUED",
            model_name="CertificateRequest",
            object_id=str(self.pk),
            detail=f"Issued {self.serial_number}",
        )

class Incident(TimeStampedModel):
    STATUS = [("OPEN","Open"),("IN_PROGRESS","In progress"),("REFERRED","Referred"),("CLOSED","Closed")]
    incident_date = models.DateTimeField(default=timezone.now)
    category = models.CharField(max_length=100)
    location = models.CharField(max_length=250, blank=True)
    description = models.TextField()
    action_taken = models.TextField(blank=True)
    status = models.CharField(max_length=15, choices=STATUS, default="OPEN")
    confidential = models.BooleanField(default=True)
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="incidents_reported")
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="incidents_assigned")
    def __str__(self):
        return f"{self.category} ({self.incident_date:%Y-%m-%d})"

class FinancialTransaction(TimeStampedModel):
    KIND = [
        ("COLLECTION", "Collection"),
        ("DISBURSEMENT", "Disbursement"),
        ("ADJUSTMENT", "Adjustment"),
    ]

    STATUS = [
        ("DRAFT", "Draft"),
        ("POSTED", "Posted"),
        ("RECONCILED", "Reconciled"),
        ("VOID", "Void"),
    ]

    COLLECTION_CATEGORY = [
        ("FUND_RAISING", "Fund Raising Funds"),
        ("DONATION", "Donations"),
        ("BARANGAY_INCOME", "Barangay Income"),
        ("COMMUNITY_CONTRIBUTION", "Community Contributions"),
        ("OTHER_COLLECTION", "Other Collections"),
    ]

    PAYMENT_SOURCE = [
        ("CASH", "Cash"),
        ("BANK", "Bank"),
    ]

    ADJUSTMENT_DIRECTION = [
        ("INCREASE", "Increase Cash on Hand"),
        ("DECREASE", "Decrease Cash on Hand"),
    ]

    # =====================================================
    # PAYMENT SOURCE
    # =====================================================

    payment_source = models.CharField(
        max_length=10,
        choices=PAYMENT_SOURCE,
        blank=True,
        default="",
        verbose_name="Payment Source",
    )

    # =====================================================
    # ADJUSTMENT FIELDS
    # =====================================================

    adjustment_direction = models.CharField(
        max_length=10,
        choices=ADJUSTMENT_DIRECTION,
        blank=True,
        default="",
        verbose_name="Adjustment Direction",
    )

    adjustment_reason = models.TextField(
        blank=True,
        default="",
        verbose_name="Adjustment Reason",
    )

    supporting_document = models.FileField(
        upload_to="treasury/adjustments/",
        blank=True,
        null=True,
        verbose_name="Supporting Document",
    )

    # =====================================================
    # TRANSACTION DATE
    # =====================================================

    transaction_date = models.DateField(
        default=timezone.localdate
    )

    # =====================================================
    # REFERENCE NUMBER
    # =====================================================

    reference_number = models.CharField(
        max_length=30,
        unique=True,
        blank=True,
        editable=False,
        db_index=True,
    )

    # =====================================================
    # TRANSACTION DETAILS
    # =====================================================

    kind = models.CharField(
        max_length=15,
        choices=KIND,
    )

    collection_category = models.CharField(
        max_length=30,
        choices=COLLECTION_CATEGORY,
        blank=True,
        default="",
    )

    description = models.CharField(
        max_length=250
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    receipt_reference = models.CharField(
        max_length=100,
        blank=True,
    )

    # =====================================================
    # TRANSACTION STATUS
    # =====================================================

    status = models.CharField(
        max_length=12,
        choices=STATUS,
        default="DRAFT",
    )

    # =====================================================
    # USERS AND APPROVAL
    # =====================================================

    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="financial_entries",
    )

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="financial_approvals",
    )

    # =====================================================
    # REFERENCE NUMBER GENERATION
    # =====================================================

    def generate_reference_number(self):
        year = self.transaction_date.year

        prefixes = {
            "COLLECTION": "COL",
            "DISBURSEMENT": "DIS",
            "ADJUSTMENT": "ADJ",
        }

        prefix = prefixes.get(self.kind, "TXN")

        last_transaction = (
            FinancialTransaction.objects
            .filter(
                kind=self.kind,
                transaction_date__year=year,
                reference_number__startswith=f"{prefix}-{year}-",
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

        return f"{prefix}-{year}-{last_number + 1:04d}"

    # =====================================================
    # SAVE METHOD
    # =====================================================

    def save(self, *args, **kwargs):
        if not self.reference_number:
            self.reference_number = self.generate_reference_number()

        super().save(*args, **kwargs)

    # =====================================================
    # STRING REPRESENTATION
    # =====================================================

    def __str__(self):
        return f"{self.kind} {self.amount} - {self.description}"

class BarangayCase(TimeStampedModel):
    STATUS = [("FILED","Filed"),("SCHEDULED","Scheduled"),("IN_PROGRESS","In progress"),("SETTLED","Settled"),("REFERRED","Referred"),("CLOSED","Closed")]
    case_number = models.CharField(max_length=50, unique=True)
    case_type = models.CharField(max_length=120)
    complaint_summary = models.TextField(blank=True, default="")
    parties_summary = models.CharField(max_length=250)
    incident_date = models.DateField(null=True, blank=True)
    hearing_date = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=15, choices=STATUS, default="FILED")
    confidential_notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    def __str__(self):
        return f"{self.case_number} - {self.case_type}"

class CaseParty(TimeStampedModel):
    PARTY_TYPES = [
        ("COMPLAINANT", "Complainant"),
        ("RESPONDENT", "Respondent"),
        ("REPRESENTATIVE", "Representative"),
    ]

    case = models.ForeignKey(
        BarangayCase,
        on_delete=models.CASCADE,
        related_name="parties",
    )

    party_type = models.CharField(
        max_length=20,
        choices=PARTY_TYPES,
    )

    # Link to an existing resident when available.
    # SET_NULL preserves the case if the resident record is removed.
    resident = models.ForeignKey(
        Resident,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="barangay_case_participations",
    )

    # Name snapshot also supports non-residents.
    full_name = models.CharField(max_length=200)
    contact_number = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    is_primary = models.BooleanField(default=False)
    notes = models.TextField(blank=True)

    def __str__(self):
        return f"{self.full_name} - {self.get_party_type_display()}"


class CaseAssignment(TimeStampedModel):
    case = models.ForeignKey(
        BarangayCase,
        on_delete=models.CASCADE,
        related_name="assignments",
    )

    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="barangay_case_assignments",
    )

    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="barangay_case_assignments_made",
    )

    assignment_role = models.CharField(
        max_length=100,
        default="Lupon Member",
    )

    assigned_at = models.DateTimeField(default=timezone.now)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["case", "assigned_to"],
                condition=models.Q(is_active=True),
                name="unique_active_case_assignment",
            ),
        ]

    def __str__(self):
        return f"{self.case.case_number} - {self.assigned_to}"


class CaseHearing(TimeStampedModel):
    HEARING_TYPES = [
        ("MEDIATION", "Mediation"),
        ("CONCILIATION", "Conciliation"),
        ("CONFERENCE", "Conference"),
        ("OTHER", "Other"),
    ]
    HEARING_TYPE_LABELS = {
        "MEDIATION": "Mediation (Pagpataliwala)",
        "CONCILIATION": "Conciliation (Pakig-uli)",
        "CONFERENCE": "Conference (Komperensya)",
    }

    STATUS = [
        ("SCHEDULED", "Scheduled"),
        ("COMPLETED", "Completed"),
        ("POSTPONED", "Postponed"),
        ("CANCELLED", "Cancelled"),
    ]

    case = models.ForeignKey(
        BarangayCase,
        on_delete=models.CASCADE,
        related_name="hearings",
    )

    hearing_type = models.CharField(
        max_length=20,
        choices=HEARING_TYPES,
        default="MEDIATION",
    )

    scheduled_at = models.DateTimeField()
    location = models.CharField(max_length=250, blank=True)
    status = models.CharField(
        max_length=15,
        choices=STATUS,
        default="SCHEDULED",
    )

    notes = models.TextField(blank=True)
    postponement_reason = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="case_hearings_created",
    )

    def get_hearing_type_display(self):
        if self.hearing_type in self.HEARING_TYPE_LABELS:
            return self.HEARING_TYPE_LABELS[self.hearing_type]
        return dict(self.HEARING_TYPES).get(self.hearing_type, self.hearing_type)

    def __str__(self):
        return f"{self.case.case_number} - {self.scheduled_at}"


class CaseHearingAttendance(TimeStampedModel):
    ATTENDANCE_STATUS = [
        ("UNRECORDED", "Not recorded"),
        ("PRESENT", "Present"),
        ("ABSENT", "Absent"),
        ("EXCUSED", "Excused absence"),
    ]

    hearing = models.ForeignKey(
        CaseHearing,
        on_delete=models.CASCADE,
        related_name="attendance_records",
    )
    party = models.ForeignKey(
        CaseParty,
        on_delete=models.CASCADE,
        related_name="hearing_attendance_records",
    )
    status = models.CharField(
        max_length=12,
        choices=ATTENDANCE_STATUS,
        default="UNRECORDED",
    )
    notes = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["hearing", "party"],
                name="unique_case_hearing_party_attendance",
            ),
        ]

    def __str__(self):
        return f"{self.hearing} - {self.party.full_name}: {self.get_status_display()}"


class CaseSummons(TimeStampedModel):
    SERVICE_STATUS = [
        ("PENDING", "Pending service"),
        ("SERVED", "Served"),
        ("FAILED", "Not served"),
    ]

    case = models.ForeignKey(
        BarangayCase,
        on_delete=models.CASCADE,
        related_name="summons_records",
    )
    respondent = models.ForeignKey(
        CaseParty,
        on_delete=models.PROTECT,
        related_name="summons_records",
    )
    hearing = models.ForeignKey(
        CaseHearing,
        on_delete=models.PROTECT,
        related_name="summons_records",
    )
    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="case_summons_prepared",
    )
    service_status = models.CharField(
        max_length=10,
        choices=SERVICE_STATUS,
        default="PENDING",
    )
    served_at = models.DateTimeField(null=True, blank=True)
    service_method = models.CharField(max_length=120, blank=True)
    served_by_name = models.CharField(max_length=200, blank=True)
    service_notes = models.TextField(blank=True)
    return_filed_at = models.DateTimeField(null=True, blank=True)
    return_notes = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["respondent", "hearing"],
                name="unique_summons_per_respondent_hearing",
            ),
        ]

    def __str__(self):
        return f"Summons for {self.respondent.full_name} - {self.case.case_number}"


class CaseProceeding(TimeStampedModel):
    case = models.ForeignKey(
        BarangayCase,
        on_delete=models.CASCADE,
        related_name="proceedings",
    )

    hearing = models.ForeignKey(
        CaseHearing,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="proceedings",
    )

    proceeding_date = models.DateTimeField(default=timezone.now)
    title = models.CharField(max_length=200)
    minutes = models.TextField()
    action_taken = models.TextField(blank=True)

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="case_proceedings_recorded",
    )

    confidential = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.case.case_number} - {self.title}"


class CaseSettlement(TimeStampedModel):
    OUTCOMES = [
        ("SETTLED", "Settled"),
        ("UNSETTLED", "Unsettled"),
        ("REFERRED", "Referred"),
        ("WITHDRAWN", "Withdrawn"),
    ]
    COMPLIANCE_STATUS = [
        ("NOT_APPLICABLE", "Not applicable"),
        ("PENDING", "Pending"),
        ("PARTIAL", "Partially complied"),
        ("COMPLIED", "Complied"),
        ("BREACHED", "Not complied"),
    ]

    case = models.ForeignKey(
        BarangayCase,
        on_delete=models.CASCADE,
        related_name="settlements",
    )

    outcome = models.CharField(
        max_length=15,
        choices=OUTCOMES,
    )

    agreement_details = models.TextField(blank=True)
    settlement_date = models.DateField(null=True, blank=True)
    compliance_deadline = models.DateField(null=True, blank=True)
    compliance_status = models.CharField(
        max_length=15,
        choices=COMPLIANCE_STATUS,
        default="NOT_APPLICABLE",
    )
    compliance_notes = models.TextField(blank=True)

    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="case_settlements_prepared",
    )

    notes = models.TextField(blank=True)

    def __str__(self):
        return f"{self.case.case_number} - {self.get_outcome_display()}"

class CaseDocument(TimeStampedModel):
    case = models.ForeignKey(
        BarangayCase,
        on_delete=models.CASCADE,
        related_name="documents",
    )

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    file = models.FileField(
        upload_to="case_documents/%Y/%m/",
    )

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="case_documents_uploaded",
    )

    confidential = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.case.case_number} - {self.title}"

class AuditLog(models.Model):
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    model_name = models.CharField(max_length=120)
    object_id = models.CharField(max_length=80, blank=True)
    detail = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    class Meta:
        ordering = ["-timestamp"]
    def __str__(self):
        return f"{self.timestamp} {self.action} {self.model_name}#{self.object_id}"


class Notification(models.Model):
    """An in-app workflow alert addressed to one specific user account."""
    CATEGORY_CHOICES = [
        ("action", "Action needed"),
        ("decision", "Decision"),
        ("update", "Update"),
    ]

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bims_notifications",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="bims_notifications_sent",
    )
    title = models.CharField(max_length=160)
    message = models.TextField(max_length=600)
    target_url = models.CharField(max_length=500, blank=True)
    category = models.CharField(
        max_length=12,
        choices=CATEGORY_CHOICES,
        default="update",
    )
    related_model = models.CharField(max_length=120, blank=True)
    related_id = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["recipient", "read_at", "created_at"]),
        ]

    def __str__(self):
        return f"{self.title} → {self.recipient}"


class Household(TimeStampedModel):
    household_no = models.CharField(max_length=40, unique=True)
    head_name = models.CharField(max_length=200)
    sitio_purok = models.CharField(max_length=120, blank=True)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="households_created")
    def __str__(self): return f"{self.household_no} — {self.head_name}"

class HealthProfile(TimeStampedModel):
    """Restricted health data; access must be limited to BHW and authorized admins."""
    resident = models.OneToOneField(Resident, on_delete=models.PROTECT, related_name="health_profile")
    blood_type = models.CharField(max_length=5, blank=True)
    allergies = models.TextField(blank=True)
    chronic_conditions = models.TextField(blank=True)
    nutrition_status = models.CharField(max_length=80, blank=True)
    vaccination_notes = models.TextField(blank=True)
    emergency_contact = models.CharField(max_length=200, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    def __str__(self): return f"Restricted health profile: {self.resident_id}"


class ChildHealthRecord(TimeStampedModel):
    """BHW child registry entry that can later be linked to a resident record."""
    resident = models.OneToOneField(
        Resident,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="child_health_record",
    )
    first_name = models.CharField(max_length=100, blank=True)
    middle_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    birth_date = models.DateField()
    sex = models.CharField(max_length=10, choices=Resident.SEX_CHOICES, blank=True)
    parent_guardian_name = models.CharField(max_length=200, blank=True)
    parent_guardian_contact = models.CharField(max_length=30, blank=True)
    place_of_birth = models.CharField(max_length=200, blank=True)
    household_no = models.CharField(max_length=40, blank=True)
    sitio_purok = models.CharField(max_length=120, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="bhw_child_records_created",
    )

    class Meta:
        ordering = ["birth_date", "last_name", "first_name", "pk"]

    @property
    def child_name(self):
        name = " ".join(
            part.strip()
            for part in (self.first_name, self.middle_name, self.last_name)
            if part and part.strip()
        )
        if name:
            return name
        if self.parent_guardian_name:
            return f"Newborn of {self.parent_guardian_name}"
        return "Newborn (name not recorded)"

    @property
    def registry_status(self):
        if not self.resident_id:
            return "Provisional"
        if self.resident.status == "PENDING":
            return "Pending resident review"
        if self.resident.status == "ACTIVE":
            return "Verified resident"
        return f"Linked ({self.resident.get_status_display()})"

    @property
    def child_code(self):
        return f"BHW-CH-{self.pk:06d}" if self.pk else "New child"

    def __str__(self):
        return self.child_name


class ChildImmunizationRecord(TimeStampedModel):
    """Restricted immunization history for a child registry entry."""
    child_profile = models.ForeignKey(
        ChildHealthRecord,
        on_delete=models.PROTECT,
        related_name="immunization_records",
    )
    resident = models.ForeignKey(
        Resident,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="legacy_immunization_records",
    )
    vaccine_name = models.CharField(max_length=120)
    dose = models.CharField(max_length=40, blank=True)
    administered_date = models.DateField()
    next_due_date = models.DateField(null=True, blank=True)
    facility = models.CharField(max_length=150, blank=True)
    notes = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="child_immunizations_recorded",
    )

    class Meta:
        ordering = ["-administered_date", "child_profile__last_name", "child_profile__first_name"]

    def __str__(self):
        return f"{self.child_profile} — {self.vaccine_name} ({self.administered_date})"

    def clean(self):
        super().clean()
        if not self.child_profile and not self.resident:
            raise ValidationError("An immunization record must be linked to a child profile.")


class ChildGuardianLink(TimeStampedModel):
    """Explicit, staff-verified permission for a resident account to view a child record."""
    RELATIONSHIP_CHOICES = [
        ("MOTHER", "Mother"),
        ("FATHER", "Father"),
        ("LEGAL_GUARDIAN", "Legal guardian"),
        ("GRANDPARENT", "Grandparent"),
        ("OTHER_CAREGIVER", "Other caregiver"),
    ]

    child = models.ForeignKey(
        ChildHealthRecord,
        on_delete=models.PROTECT,
        related_name="guardian_links",
    )
    account_application = models.ForeignKey(
        "core.ResidentAccountApplication",
        on_delete=models.PROTECT,
        related_name="child_guardian_links",
    )
    relationship = models.CharField(max_length=20, choices=RELATIONSHIP_CHOICES)
    verification_note = models.TextField(
        help_text="Briefly record how the relationship was verified. Do not enter sensitive ID numbers."
    )
    linked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="child_guardian_links_created",
    )
    linked_at = models.DateTimeField(default=timezone.now)
    is_active = models.BooleanField(default=True, db_index=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="child_guardian_links_revoked",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-is_active", "-linked_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["child", "account_application"],
                condition=models.Q(is_active=True),
                name="uniq_active_child_guardian_account",
            ),
        ]

    def __str__(self):
        return f"{self.child} — {self.account_application.user} ({self.get_relationship_display()})"

class AssetInventory(TimeStampedModel):
    STATUS = [("AVAILABLE","Available"),("IN_USE","In use"),("REPAIR","Under repair"),("DISPOSED","Disposed")]
    CONDITION = [("GOOD", "Good"), ("FAIR", "Fair"), ("POOR", "Poor"), ("UNSERVICEABLE", "Unserviceable")]
    asset_code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField(default=1)
    unit_value = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    location = models.CharField(max_length=200, blank=True)
    custodian = models.CharField(max_length=150, blank=True)
    serial_number = models.CharField(max_length=120, blank=True)
    condition = models.CharField(max_length=20, choices=CONDITION, default="GOOD")
    status = models.CharField(max_length=12, choices=STATUS, default="AVAILABLE")
    acquired_date = models.DateField(null=True, blank=True)
    funding_source = models.CharField(max_length=150, blank=True)
    supplier = models.CharField(max_length=200, blank=True)
    purchase_reference = models.CharField(max_length=100, blank=True)
    warranty_expiry = models.DateField(null=True, blank=True)
    disposed_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    @property
    def recorded_value(self):
        return self.quantity * self.unit_value

    def __str__(self):
        return f"{self.asset_code} — {self.name}"


class AssetActivity(TimeStampedModel):
    EVENT_TYPES = [
        ("TRANSFER", "Transfer / reassignment"),
        ("REPAIR", "Sent for repair"),
        ("REPAIR_COMPLETE", "Repair completed"),
        ("CONDITION", "Condition update"),
        ("QUANTITY", "Quantity adjustment"),
        ("DISPOSE", "Disposal recorded"),
        ("NOTE", "Note"),
    ]

    asset = models.ForeignKey(AssetInventory, on_delete=models.CASCADE, related_name="activities")
    event_type = models.CharField(max_length=20, choices=EVENT_TYPES)
    previous_location = models.CharField(max_length=200, blank=True)
    new_location = models.CharField(max_length=200, blank=True)
    previous_custodian = models.CharField(max_length=150, blank=True)
    new_custodian = models.CharField(max_length=150, blank=True)
    previous_status = models.CharField(max_length=12, choices=AssetInventory.STATUS, blank=True)
    new_status = models.CharField(max_length=12, choices=AssetInventory.STATUS, blank=True)
    previous_quantity = models.PositiveIntegerField(null=True, blank=True)
    new_quantity = models.PositiveIntegerField(null=True, blank=True)
    condition = models.CharField(max_length=20, choices=AssetInventory.CONDITION, blank=True)
    details = models.TextField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.get_event_type_display()} — {self.asset.asset_code}"


class AssetInventoryCount(TimeStampedModel):
    STATUS = [("DRAFT", "In progress"), ("COMPLETED", "Completed")]

    title = models.CharField(max_length=160)
    count_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=12, choices=STATUS, default="DRAFT")
    notes = models.TextField(blank=True)
    unrecorded_assets = models.TextField(blank=True)
    prepared_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-count_date", "-pk"]

    def __str__(self):
        return f"{self.title} ({self.count_date:%Y-%m-%d})"


class AssetInventoryCountItem(TimeStampedModel):
    count = models.ForeignKey(AssetInventoryCount, on_delete=models.CASCADE, related_name="items")
    asset = models.ForeignKey(AssetInventory, on_delete=models.PROTECT, related_name="count_entries")
    asset_code_snapshot = models.CharField(max_length=50, blank=True)
    asset_name_snapshot = models.CharField(max_length=200, blank=True)
    category_snapshot = models.CharField(max_length=100, blank=True)
    serial_number_snapshot = models.CharField(max_length=120, blank=True)
    expected_quantity = models.PositiveIntegerField(default=0)
    expected_location = models.CharField(max_length=200, blank=True)
    expected_condition = models.CharField(max_length=20, choices=AssetInventory.CONDITION, blank=True)
    counted_quantity = models.PositiveIntegerField(null=True, blank=True)
    found_location = models.CharField(max_length=200, blank=True)
    found_condition = models.CharField(max_length=20, choices=AssetInventory.CONDITION, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["asset__asset_code", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["count", "asset"], name="uniq_asset_per_physical_count"),
        ]

    @property
    def variance(self):
        if self.counted_quantity is None:
            return None
        return self.counted_quantity - self.expected_quantity

    @property
    def has_discrepancy(self):
        if self.counted_quantity is None:
            return False
        if self.variance != 0:
            return True
        if self.found_location.strip().casefold() != self.expected_location.strip().casefold():
            return True
        return bool(
            self.found_condition
            and self.expected_condition
            and self.found_condition != self.expected_condition
        )

    @property
    def is_verified(self):
        if self.counted_quantity is None:
            return False
        if self.counted_quantity == 0:
            return bool(self.notes.strip())
        return bool(self.found_location.strip() and self.found_condition)

    def __str__(self):
        return f"{self.asset_code_snapshot or self.asset.asset_code} — {self.count.title}"

class Announcement(TimeStampedModel):
    CATEGORY_CHOICES = [
        ("EMERGENCY", "Emergency & Weather"),
        ("HEALTH", "Health & BHW"),
        ("SERVICES", "Barangay Services"),
        ("MEETINGS", "Meetings"),
        ("PROJECTS", "Programs & Projects"),
        ("GENERAL", "General"),
    ]
    PRIORITY_CHOICES = [
        ("STANDARD", "Standard"),
        ("IMPORTANT", "Important"),
        ("URGENT", "Urgent"),
    ]
    WORKFLOW_STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("FOR_REVIEW", "For review"),
        ("CHANGES_REQUESTED", "Changes requested"),
        ("APPROVED", "Approved"),
        ("ARCHIVED", "Archived"),
    ]

    title = models.CharField(max_length=200)
    body = models.TextField()
    title_bisaya = models.CharField(max_length=200, blank=True)
    body_bisaya = models.TextField(blank=True)
    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES,
        default="GENERAL",
        db_index=True,
    )
    priority = models.CharField(
        max_length=12,
        choices=PRIORITY_CHOICES,
        default="STANDARD",
        db_index=True,
    )
    venue = models.CharField(max_length=250, blank=True)
    contact_person = models.CharField(max_length=150, blank=True)
    contact_number = models.CharField(max_length=40, blank=True)
    attachment = models.FileField(
        upload_to="announcements/%Y/%m/",
        blank=True,
    )
    is_pinned = models.BooleanField(default=False, db_index=True)
    published = models.BooleanField(default=False)
    publish_from = models.DateTimeField(null=True, blank=True)
    publish_until = models.DateTimeField(null=True, blank=True)
    workflow_status = models.CharField(
        max_length=20,
        choices=WORKFLOW_STATUS_CHOICES,
        default="DRAFT",
        db_index=True,
    )
    review_note = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="announcements_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    residents_notified_at = models.DateTimeField(null=True, blank=True)

    @property
    def effective_status(self):
        if self.workflow_status == "APPROVED" and self.published:
            now = timezone.now()
            if self.publish_from and self.publish_from > now:
                return "Scheduled"
            if self.publish_until and self.publish_until < now:
                return "Expired"
            return "Published"
        return self.get_workflow_status_display()

    def __str__(self): return self.title

class PublicIncidentTicket(TimeStampedModel):
    STATUS = [("SUBMITTED","Submitted"),("REVIEW","Under review"),("REFERRED","Referred"),("CLOSED","Closed")]
    ticket_number = models.CharField(max_length=40, unique=True, blank=True)
    reporter_name = models.CharField(max_length=160)
    contact_number = models.CharField(max_length=40, blank=True)
    category = models.CharField(max_length=100)
    location = models.CharField(max_length=250, blank=True)
    description = models.TextField()
    status = models.CharField(max_length=12, choices=STATUS, default="SUBMITTED")
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    def save(self, *args, **kwargs):
        if not self.ticket_number:
            super().save(*args, **kwargs)
            self.ticket_number = f"PUB-{timezone.now():%Y%m%d}-{self.pk:06d}"
            return super().save(update_fields=["ticket_number", "updated_at"])
        return super().save(*args, **kwargs)
    def __str__(self): return self.ticket_number or "Public incident ticket"

class ArchiveRecord(models.Model):
    source_model = models.CharField(max_length=100)
    source_pk = models.CharField(max_length=80)
    record_snapshot = models.JSONField()
    archived_at = models.DateTimeField(auto_now_add=True)
    archived_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    hmac_sha256 = models.CharField(max_length=64)
    reason = models.CharField(max_length=250)
    restored_at = models.DateTimeField(null=True, blank=True)
    restored_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="archives_restored")
    class Meta: ordering = ["-archived_at"]
    def __str__(self): return f"{self.source_model} #{self.source_pk} archived {self.archived_at:%Y-%m-%d}"

class SyncOutbox(models.Model):
    STATUS = [("PENDING","Pending"),("SENT","Sent"),("FAILED","Failed"),("CONFLICT","Conflict")]
    event_uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    entity_type = models.CharField(max_length=100)
    entity_id = models.CharField(max_length=80)
    payload = models.JSONField()
    payload_hmac = models.CharField(max_length=64)
    status = models.CharField(max_length=10, choices=STATUS, default="PENDING")
    created_at = models.DateTimeField(auto_now_add=True)
    attempted_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    class Meta: ordering = ["created_at"]
    def __str__(self): return f"{self.entity_type} {self.entity_id} ({self.status})"
class ResidentAccountApplication(models.Model):
    STATUS_PENDING = "PENDING"
    STATUS_APPROVED = "APPROVED"
    STATUS_REJECTED = "REJECTED"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="resident_account_application",
    )

    resident = models.ForeignKey(
        "core.Resident",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="account_applications",
    )

    # Resident's Personal Information
    first_name = models.CharField(max_length=150, blank=True, default="")
    middle_name = models.CharField(max_length=150, blank=True, default="")
    last_name = models.CharField(max_length=150, blank=True, default="")
    suffix = models.CharField(max_length=20, blank=True, default="")
    sex = models.CharField(max_length=10, blank=True, default="")
    birth_date = models.DateField()

    civil_status = models.CharField(max_length=20, blank=True, default="")

    # Resident's Contact Information
    contact_number = models.CharField(max_length=30)
    address = models.TextField()
    sitio_purok = models.CharField(max_length=100, blank=True, default="")

    # Household Information
    household_no = models.CharField(max_length=50, blank=True, default="")

    # Occupation
    occupation = models.CharField(max_length=100, blank=True, default="")
    other_occupation = models.CharField(max_length=150, blank=True, default="")

    # Spouse Information (applicable to married residents)
    spouse_first_name = models.CharField(max_length=150, blank=True, default="")
    spouse_middle_name = models.CharField(max_length=150, blank=True, default="")
    spouse_last_name = models.CharField(max_length=150, blank=True, default="")
    spouse_birth_date = models.DateField(null=True, blank=True)
    spouse_occupation = models.CharField(max_length=100, blank=True, default="")
    spouse_contact_number = models.CharField(max_length=30, blank=True, default="")

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
        db_index=True,
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_resident_applications",
    )

    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return (
            f"{self.user.username} - {self.get_status_display()}"
        )


class BarangayIDApplication(TimeStampedModel):
    REQUEST_TYPES = [
        ("NEW", "New Barangay ID"),
        ("RENEWAL", "Renewal"),
        ("REPLACEMENT", "Replacement - lost or damaged ID"),
    ]
    STATUS_CHOICES = [
        ("SUBMITTED", "Submitted"),
        ("IN_REVIEW", "Under Secretary Review"),
        ("APPROVED", "Approved - Ready for Issuance"),
        ("REJECTED", "Rejected"),
        ("ISSUED", "Issued"),
        ("SUPERSEDED", "Replaced by a newer ID"),
        ("REVOKED", "Revoked"),
    ]
    REQUEST_CHANNELS = [
        ("PORTAL", "Resident portal"),
        ("WALK_IN", "Walk-in"),
    ]

    resident = models.ForeignKey(
        "core.Resident",
        on_delete=models.PROTECT,
        related_name="barangay_id_applications",
    )
    account_application = models.ForeignKey(
        "core.ResidentAccountApplication",
        on_delete=models.PROTECT,
        related_name="barangay_id_applications",
        null=True,
        blank=True,
    )
    request_type = models.CharField(max_length=12, choices=REQUEST_TYPES)
    request_channel = models.CharField(
        max_length=12,
        choices=REQUEST_CHANNELS,
        default="PORTAL",
        db_index=True,
    )
    application_number = models.CharField(
        max_length=40,
        unique=True,
        null=True,
        blank=True,
    )
    id_number = models.CharField(max_length=40, unique=True, null=True, blank=True)
    verification_token = models.CharField(
        max_length=64,
        unique=True,
        null=True,
        blank=True,
    )
    reason = models.TextField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default="SUBMITTED",
        db_index=True,
    )
    previous_id = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reissue_applications",
    )
    is_current = models.BooleanField(default=False, db_index=True)

    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="barangay_ids_prepared",
    )
    prepared_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="barangay_ids_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="barangay_ids_issued",
    )
    issued_at = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="barangay_ids_revoked",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["resident"],
                condition=models.Q(is_current=True),
                name="uniq_bid_current_resident",
            ),
            models.UniqueConstraint(
                fields=["resident"],
                condition=models.Q(
                    status__in=["SUBMITTED", "IN_REVIEW", "APPROVED"]
                ),
                name="uniq_bid_open_per_resident",
            ),
        ]

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new and not self.application_number:
            self.application_number = (
                f"BID-REQ-{timezone.localdate().year}-{self.pk:06d}"
            )
            super().save(update_fields=["application_number", "updated_at"])

    @property
    def effective_status(self):
        if (
            self.status == "ISSUED"
            and self.valid_until
            and self.valid_until < timezone.localdate()
        ):
            return "Expired"
        return self.get_status_display()

    def __str__(self):
        return self.id_number or self.application_number or f"Barangay ID request #{self.pk}"

class CashManagement(TimeStampedModel):
    TYPE_CHOICES = [
        ("BANK_DEPOSIT", "Bank Deposit"),
        ("CASH_DEDUCTION", "Cash Deduction"),
    ]

    STATUS_CHOICES = [
        ("PENDING", "Pending Verification"),
        ("VERIFIED", "Verified"),
        ("REJECTED", "Rejected"),
        ("CANCELLED", "Cancelled"),
    ]

    transaction_date = models.DateField(default=timezone.localdate)

    reference_number = models.CharField(
        max_length=30,
        unique=True,
        blank=True,
        editable=False,
        db_index=True,
    )

    transaction_type = models.CharField(
        max_length=20,
        choices=TYPE_CHOICES,
    )

    description = models.CharField(max_length=250)

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    reference_number_external = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="External Reference Number",
    )

    supporting_document = models.FileField(
        upload_to="cash_management/%Y/%m/",
        null=True,
        blank=True,
    )

    status = models.CharField(
        max_length=12,
        choices=STATUS_CHOICES,
        default="PENDING",
    )

    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="cash_management_entries",
    )

    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cash_management_verifications",
    )

    verified_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    verification_remarks = models.TextField(
        blank=True,
    )

    def generate_reference_number(self):
        year = self.transaction_date.year

        prefixes = {
            "BANK_DEPOSIT": "DEP",
            "CASH_DEDUCTION": "CDT",
        }

        prefix = prefixes.get(self.transaction_type, "CME")

        last_entry = (
            CashManagement.objects
            .filter(
                transaction_type=self.transaction_type,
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

        return f"{prefix}-{year}-{last_number + 1:04d}"

    def save(self, *args, **kwargs):
        if not self.reference_number:
            self.reference_number = self.generate_reference_number()

        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.reference_number} - "
            f"{self.get_transaction_type_display()} "
            f"₱{self.amount:,.2f} - {self.description}"
        )

def current_fiscal_year():
    return timezone.localdate().year

class BarangaySettings(TimeStampedModel):
    active_fiscal_year = models.PositiveIntegerField(
    default=current_fiscal_year,
    verbose_name="Active Fiscal Year",
    help_text="Only records belonging to this year appear in active-year views.",
    )
    barangay_name = models.CharField(
        max_length=200,
        blank=True,
        default="",
    )

    municipality = models.CharField(
        max_length=200,
        blank=True,
        default="",
    )

    province = models.CharField(
        max_length=200,
        blank=True,
        default="",
    )

    region = models.CharField(
        max_length=200,
        blank=True,
        default="",
    )

    office_address = models.TextField(blank=True, default="")

    contact_number = models.CharField(
        max_length=30,
        blank=True,
        default="",
    )

    official_email = models.EmailField(
        blank=True,
        default="",
    )

    punong_barangay_name = models.CharField(
        max_length=200,
        blank=True,
        default="",
    )

    # Official Barangay Seal
    barangay_seal = models.ImageField(
        upload_to="barangay_settings/",
        blank=True,
    )

    # Dynamic Login Background
    login_background = models.ImageField(
        upload_to="barangay_settings/backgrounds/",
        blank=True,
    )

    # Dynamic Resident Registration Background
    registration_background = models.ImageField(
        upload_to="barangay_settings/backgrounds/",
        blank=True,
    )

    def __str__(self):
        return self.barangay_name or "Barangay System Settings"

    class Meta:
        verbose_name = "Barangay System Settings"
        verbose_name_plural = "Barangay System Settings"

class TreasuryYearEndClosing(TimeStampedModel):

    STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("APPROVED", "Approved"),
    ]

    fiscal_year = models.PositiveIntegerField(
        unique=True,
        verbose_name="Fiscal Year",
    )

    beginning_cash_on_hand = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
        verbose_name="Beginning Cash on Hand",
    )

    ending_cash_on_hand = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
        verbose_name="Ending Cash on Hand",
    )

    status = models.CharField(
        max_length=12,
        choices=STATUS_CHOICES,
        default="DRAFT",
    )

    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="treasury_closings_prepared",
    )

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="treasury_closings_approved",
    )

    approved_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    remarks = models.TextField(blank=True)

    def __str__(self):
        return f"Treasury Year-End Closing FY {self.fiscal_year}"


class TreasuryYearEndReopenRequest(TimeStampedModel):
    STATUS_CHOICES = [
        ("PENDING", "Pending independent approval"),
        ("APPROVED", "Approved"),
        ("REJECTED", "Rejected"),
    ]

    closing = models.ForeignKey(
        TreasuryYearEndClosing,
        on_delete=models.PROTECT,
        related_name="reopen_requests",
    )
    revision_number = models.PositiveIntegerField()
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default="PENDING",
        db_index=True,
    )
    reason = models.TextField()
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="treasury_year_reopen_requests",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="treasury_year_reopen_reviews",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_notes = models.TextField(blank=True)
    approved_snapshot = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["closing", "revision_number"],
                name="unique_treasury_reopen_revision",
            ),
            models.UniqueConstraint(
                fields=["closing"],
                condition=models.Q(status="PENDING"),
                name="unique_pending_treasury_reopen",
            ),
        ]

    def __str__(self):
        return (
            f"Reopen request FY{self.closing.fiscal_year} "
            f"revision {self.revision_number} ({self.status})"
        )


class TreasuryOpeningBalance(TimeStampedModel):
    fiscal_year = models.PositiveIntegerField(
        unique=True,
        verbose_name="Fiscal Year",
    )

    beginning_cash_on_hand = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
        verbose_name="Beginning Cash on Hand",
    )

    carried_forward_from = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Carried Forward From Fiscal Year",
    )

    remarks = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="treasury_opening_balances_created",
    )

    def __str__(self):
        return (
            f"Treasury Opening Balance FY "
            f"{self.fiscal_year}"
        )


class MonthlyMeeting(TimeStampedModel):
    MEETING_TYPES = [
        ("REGULAR", "Regular monthly meeting"),
        ("SPECIAL", "Special meeting"),
    ]
    STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("FOR_REVIEW", "For review"),
        ("CHANGES_REQUESTED", "Changes requested"),
        ("FINALIZED", "Finalized"),
    ]

    meeting_type = models.CharField(
        max_length=12,
        choices=MEETING_TYPES,
        default="REGULAR",
    )
    meeting_date = models.DateField(db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField(null=True, blank=True)
    venue = models.CharField(max_length=250)
    presiding_officer = models.CharField(max_length=200)
    secretary_name = models.CharField(
        max_length=200,
        blank=True,
        help_text="Secretary name saved with this meeting for the printed record.",
    )
    opening_notes = models.TextField(blank=True)
    adjournment_notes = models.TextField(blank=True)
    next_meeting_date = models.DateField(null=True, blank=True)
    next_meeting_venue = models.CharField(max_length=250, blank=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="DRAFT",
        db_index=True,
    )
    prepared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="monthly_meetings_prepared",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="monthly_meetings_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    finalized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="monthly_meetings_finalized",
    )
    finalized_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-meeting_date", "-start_time", "-pk"]

    def __str__(self):
        return f"{self.get_meeting_type_display()} — {self.meeting_date:%B %Y}"


class MonthlyMeetingAttendee(TimeStampedModel):
    ATTENDANCE_CHOICES = [
        ("PRESENT", "Present"),
        ("ABSENT", "Absent"),
        ("EXCUSED", "Excused"),
    ]

    meeting = models.ForeignKey(
        MonthlyMeeting,
        on_delete=models.CASCADE,
        related_name="attendees",
    )
    full_name = models.CharField(max_length=200)
    position = models.CharField(max_length=150, blank=True)
    attendance_status = models.CharField(
        max_length=10,
        choices=ATTENDANCE_CHOICES,
        default="PRESENT",
    )
    notes = models.CharField(max_length=300, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]

    def __str__(self):
        return f"{self.full_name} — {self.get_attendance_status_display()}"


class MonthlyMeetingAgendaItem(TimeStampedModel):
    meeting = models.ForeignKey(
        MonthlyMeeting,
        on_delete=models.CASCADE,
        related_name="agenda_items",
    )
    sort_order = models.PositiveSmallIntegerField(default=0)
    title = models.CharField(max_length=250)
    discussion = models.TextField(blank=True)
    decision = models.TextField(blank=True)
    action_owner = models.CharField(max_length=200, blank=True)
    due_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["sort_order", "pk"]

    def __str__(self):
        return f"{self.sort_order}. {self.title}"


class MonthlyMeetingMinutesRevision(models.Model):
    SOURCE_CHOICES = [
        ("MANUAL", "Manual edit"),
        ("AI_ASSISTED", "AI-assisted revision accepted"),
    ]
    meeting = models.ForeignKey(
        MonthlyMeeting,
        on_delete=models.CASCADE,
        related_name="minutes_revisions",
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="monthly_meeting_minutes_revisions",
    )
    source = models.CharField(
        max_length=20,
        choices=SOURCE_CHOICES,
        default="MANUAL",
    )
    snapshot_before = models.JSONField(default=dict)
    snapshot_after = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"Minutes revision for {self.meeting} at {self.created_at:%Y-%m-%d %H:%M}"
