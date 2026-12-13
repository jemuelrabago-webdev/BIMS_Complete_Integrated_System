# Initial schema for BIMS core models.
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="AuditLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("timestamp", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("action", models.CharField(max_length=80)),
                ("model_name", models.CharField(max_length=120)),
                ("object_id", models.CharField(blank=True, max_length=80)),
                ("detail", models.TextField(blank=True)),
                ("ip_address", models.GenericIPAddressField(blank=True, null=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-timestamp"]},
        ),
        migrations.CreateModel(
            name="BarangayCase",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("case_number", models.CharField(max_length=50, unique=True)),
                ("case_type", models.CharField(max_length=120)),
                ("parties_summary", models.CharField(max_length=250)),
                ("incident_date", models.DateField(blank=True, null=True)),
                ("hearing_date", models.DateTimeField(blank=True, null=True)),
                ("status", models.CharField(choices=[("FILED", "Filed"), ("SCHEDULED", "Scheduled"), ("IN_PROGRESS", "In progress"), ("SETTLED", "Settled"), ("REFERRED", "Referred"), ("CLOSED", "Closed")], default="FILED", max_length=15)),
                ("confidential_notes", models.TextField(blank=True)),
                ("created_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="FinancialTransaction",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("transaction_date", models.DateField(default=django.utils.timezone.localdate)),
                ("kind", models.CharField(choices=[("COLLECTION", "Collection"), ("DISBURSEMENT", "Disbursement"), ("ADJUSTMENT", "Adjustment")], max_length=15)),
                ("description", models.CharField(max_length=250)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=12)),
                ("receipt_reference", models.CharField(blank=True, max_length=100)),
                ("status", models.CharField(choices=[("DRAFT", "Draft"), ("POSTED", "Posted"), ("RECONCILED", "Reconciled"), ("VOID", "Void")], default="DRAFT", max_length=12)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="financial_approvals", to=settings.AUTH_USER_MODEL)),
                ("entered_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="financial_entries", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="Incident",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("incident_date", models.DateTimeField(default=django.utils.timezone.now)),
                ("category", models.CharField(max_length=100)),
                ("location", models.CharField(blank=True, max_length=250)),
                ("description", models.TextField()),
                ("action_taken", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("OPEN", "Open"), ("IN_PROGRESS", "In progress"), ("REFERRED", "Referred"), ("CLOSED", "Closed")], default="OPEN", max_length=15)),
                ("confidential", models.BooleanField(default=True)),
                ("assigned_to", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="incidents_assigned", to=settings.AUTH_USER_MODEL)),
                ("reported_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="incidents_reported", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="Resident",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("first_name", models.CharField(max_length=100)),
                ("middle_name", models.CharField(blank=True, max_length=100)),
                ("last_name", models.CharField(max_length=100)),
                ("suffix", models.CharField(blank=True, max_length=20)),
                ("birth_date", models.DateField(blank=True, null=True)),
                ("sex", models.CharField(blank=True, max_length=30)),
                ("household_no", models.CharField(blank=True, max_length=40)),
                ("sitio_purok", models.CharField(blank=True, max_length=120)),
                ("address", models.TextField(blank=True)),
                ("contact_number", models.CharField(blank=True, max_length=30)),
                ("status", models.CharField(choices=[("PENDING", "Pending review"), ("ACTIVE", "Active/verified"), ("INACTIVE", "Inactive"), ("ARCHIVED", "Archived")], default="PENDING", max_length=12)),
                ("notes", models.TextField(blank=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="resident_entries", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["last_name", "first_name"]},
        ),
        migrations.CreateModel(
            name="CertificateRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("certificate_type", models.CharField(choices=[("RESIDENCY", "Certificate of Residency"), ("INDIGENCY", "Certificate of Indigency"), ("CLEARANCE", "Barangay Clearance"), ("OTHER", "Other authorized certificate")], max_length=20)),
                ("purpose", models.CharField(max_length=250)),
                ("status", models.CharField(choices=[("SUBMITTED", "Submitted"), ("REVIEW", "Under review"), ("APPROVED", "Approved"), ("REJECTED", "Rejected"), ("ISSUED", "Issued"), ("CANCELLED", "Cancelled")], default="SUBMITTED", max_length=12)),
                ("serial_number", models.CharField(blank=True, max_length=50, unique=True)),
                ("fee_amount", models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                ("notes", models.TextField(blank=True)),
                ("issued_at", models.DateTimeField(blank=True, null=True)),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="approved_certificates", to=settings.AUTH_USER_MODEL)),
                ("requested_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="certificate_requests", to=settings.AUTH_USER_MODEL)),
                ("resident", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="certificate_requests", to="core.resident")),
            ],
        ),
    ]
