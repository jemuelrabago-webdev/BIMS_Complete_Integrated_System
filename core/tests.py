from core.models import BarangaySettings
from core.models import TreasuryOpeningBalance
from core.models import TreasuryYearEndClosing
from django.core.management import call_command
from django.core.management.base import CommandError
from io import StringIO
from django.contrib.auth.models import User, Group
from django.urls import reverse
from .models import (
    Resident,
    FinancialTransaction,
    PublicIncidentTicket,
    Announcement,
    Incident,
)
from django.utils import timezone
from datetime import date
import hashlib
import hmac
import json
from datetime import timedelta
from django.conf import settings
from django.test import override_settings
from django.test import TestCase, override_settings
from .models import ArchiveRecord
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from .forms import (
    ResidentForm,
    TransactionForm,
    HouseholdForm,
    HealthProfileForm,
    IncidentForm,
)
from .models import AuditLog, CertificateRequest, FinancialTransaction, Resident, Household,  HealthProfile

User = get_user_model()


def make_user(username, role=None):
    user = User.objects.create_user(username=username, password="Test-password-123")
    if role:
        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)
    return user


class BIMSCoreSmokeTests(TestCase):
    def test_home_page_redirects_or_loads(self):
        response = self.client.get(reverse("dashboard"))
        self.assertIn(response.status_code, (200, 302))

    def test_login_page_loads(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)

    def test_residents_page_requires_login(self):
        response = self.client.get(reverse("residents"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)


class ResidentRegistryTests(TestCase):

    def test_resident_dashboard_summary_counts_all_statuses(self):
        Resident.objects.create(
            first_name="Pending",
            last_name="Resident",
            status="PENDING",
        )
        Resident.objects.create(
            first_name="Active",
            last_name="Resident",
            status="ACTIVE",
        )
        Resident.objects.create(
            first_name="Inactive",
            last_name="Resident",
            status="INACTIVE",
        )
        Resident.objects.create(
            first_name="Archived",
            last_name="Resident",
            status="ARCHIVED",
        )

        response = self.client.get(reverse("residents"))

        self.assertEqual(response.status_code, 200)
        summary = response.context["resident_summary"]

        self.assertEqual(summary["total"], 4)
        self.assertEqual(summary["pending"], 1)
        self.assertEqual(summary["active"], 1)
        self.assertEqual(summary["inactive"], 1)
        self.assertEqual(summary["archived"], 1)

    def test_resident_dashboard_summary_is_independent_of_filters(self):
        Resident.objects.create(
            first_name="Maria",
            last_name="Santos",
            status="PENDING",
            sitio_purok="Purok 1",
        )
        Resident.objects.create(
            first_name="Juan",
            last_name="Reyes",
            status="ACTIVE",
            sitio_purok="Purok 2",
        )

        response = self.client.get(
            reverse("residents"),
            {"status": "PENDING", "purok": "Purok 1"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page_obj"].paginator.count, 1)

        summary = response.context["resident_summary"]
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["pending"], 1)
        self.assertEqual(summary["active"], 1)

    def test_resident_dashboard_summary_cards_render(self):
        response = self.client.get(reverse("residents"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Total Residents")
        self.assertContains(response, "Pending Review")
        self.assertContains(response, "Active Residents")
        self.assertContains(response, "Inactive Residents")
        self.assertContains(response, "Archived Records")

    def setUp(self):
        self.user = make_user("registryuser", "Barangay Secretary")
        self.client.force_login(self.user)


    def test_archived_resident_cannot_be_deactivated_again(self):
        resident = Resident.objects.create(
            first_name="Rosa",
            last_name="Dela Cruz",
            status="ARCHIVED",
        )

        response = self.client.post(
            reverse("resident_deactivate", args=[resident.pk])
        )

        self.assertRedirects(response, reverse("residents"))
        resident.refresh_from_db()
        self.assertEqual(resident.status, "ARCHIVED")
        self.assertFalse(
            AuditLog.objects.filter(
                action="DEACTIVATE",
                object_id=str(resident.pk),
            ).exists()
        )

    def test_deactivating_already_inactive_resident_does_not_log_again(self):
        resident = Resident.objects.create(
            first_name="Pedro",
            last_name="Santos",
            status="INACTIVE",
        )

        response = self.client.post(
            reverse("resident_deactivate", args=[resident.pk])
        )

        self.assertRedirects(response, reverse("residents"))
        resident.refresh_from_db()
        self.assertEqual(resident.status, "INACTIVE")
        self.assertFalse(
            AuditLog.objects.filter(
                action="DEACTIVATE",
                object_id=str(resident.pk),
            ).exists()
        )


    def resident_payload(self, **overrides):
        payload = {
            "first_name": "Maria", "middle_name": "", "last_name": "Santos", "suffix": "",
            "birth_date": "1990-05-10", "sex": "Female", "household_no": "HH-001",
            "sitio_purok": "Purok 1", "address": "Sample address", "contact_number": "",
            "status": "PENDING", "notes": "",
        }
        payload.update(overrides)
        return payload
    def test_authorized_session_can_create_resident(self):
        Household.objects.get_or_create(
            household_no="HH-001",
            defaults={
                "head_name": "Test Household Head",
                "sitio_purok": "Purok 1",
                "address": "Test Address",
            },
        )

        response = self.client.post(
            reverse("resident_create"),
            self.resident_payload(),
        )

        if response.status_code == 200:
            print("CREATE FORM ERRORS:", response.context["form"].errors)

        self.assertRedirects(response, reverse("residents"))

        resident = Resident.objects.get(
            first_name="Maria",
            last_name="Santos",
        )
        self.assertEqual(resident.created_by, self.user)
        self.assertTrue(
            AuditLog.objects.filter(
                model_name="Resident",
                object_id=str(resident.pk),
            ).exists()
        )

    def test_duplicate_name_and_birth_date_is_rejected(self):
        Resident.objects.create(first_name="Maria", last_name="Santos", birth_date=date(1990, 5, 10))
        form = ResidentForm(data=self.resident_payload())
        self.assertFalse(form.is_valid())
        self.assertTrue(any("already exists" in error for error in form.non_field_errors()))


    def test_resident_edit_updates_record(self):
        Household.objects.get_or_create(
            household_no="HH-001",
            defaults={
                "head_name": "Test Household Head",
                "sitio_purok": "Purok 1",
                "address": "Test Address",
            },
        )

        resident = Resident.objects.create(
            first_name="Ana",
            last_name="Reyes",
            birth_date=date(1988, 1, 1),
        )

        response = self.client.post(
            reverse("resident_edit", args=[resident.pk]),
            self.resident_payload(
                first_name="Anna",
                last_name="Reyes",
                birth_date="1988-01-01",
            ),
        )

        if response.status_code == 200:
            print("EDIT FORM ERRORS:", response.context["form"].errors)

        self.assertRedirects(response, reverse("residents"))

        resident.refresh_from_db()
        self.assertEqual(resident.first_name, "Anna")

    def test_deactivate_requires_post(self):
        resident = Resident.objects.create(first_name="Ana", last_name="Reyes")
        response = self.client.get(reverse("resident_deactivate", args=[resident.pk]))
        self.assertEqual(response.status_code, 405)
        resident.refresh_from_db()
        self.assertNotEqual(resident.status, "INACTIVE")

    def test_post_deactivates_resident_and_logs_action(self):
        resident = Resident.objects.create(first_name="Ana", last_name="Reyes")
        response = self.client.post(reverse("resident_deactivate", args=[resident.pk]))
        self.assertRedirects(response, reverse("residents"))
        resident.refresh_from_db()
        self.assertEqual(resident.status, "INACTIVE")
        self.assertTrue(AuditLog.objects.filter(action="DEACTIVATE", object_id=str(resident.pk)).exists())

    def test_user_without_write_role_cannot_create_resident(self):
        viewer = make_user("bhw-viewer", "BHW")
        self.client.force_login(viewer)
        response = self.client.post(reverse("resident_create"), self.resident_payload(first_name="No", last_name="Permission"))
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Resident.objects.filter(first_name="No").exists())

    def test_authorized_user_can_activate_pending_resident(self):
        resident = Resident.objects.create(
            first_name="Pedro",
            last_name="Cruz",
            status="PENDING",
        )

        response = self.client.post(
            reverse("resident_activate", args=[resident.pk])
        )

        self.assertRedirects(response, reverse("residents"))

        resident.refresh_from_db()
        self.assertEqual(resident.status, "ACTIVE")

        self.assertTrue(
            AuditLog.objects.filter(
                actor=self.user,
                action="ACTIVATE",
                object_id=str(resident.pk),
            ).exists()
        )

    def test_archived_resident_cannot_be_activated(self):
        resident = Resident.objects.create(
            first_name="Rosa",
            last_name="Dela Cruz",
            status="ARCHIVED",
        )

        response = self.client.post(
            reverse("resident_activate", args=[resident.pk])
        )

        self.assertRedirects(response, reverse("residents"))

        resident.refresh_from_db()
        self.assertEqual(resident.status, "ARCHIVED")

        self.assertFalse(
            AuditLog.objects.filter(
                action="ACTIVATE",
                object_id=str(resident.pk),
            ).exists()
        )

    def test_bhw_cannot_edit_resident(self):
        resident = Resident.objects.create(
            first_name="Ana",
            last_name="Reyes",
        )

        bhw = make_user("resident_edit_bhw", "BHW")
        self.client.force_login(bhw)

        response = self.client.post(
            reverse("resident_edit", args=[resident.pk]),
            self.resident_payload(
                first_name="Unauthorized",
                last_name="Change",
            ),
        )

        self.assertEqual(response.status_code, 403)

        resident.refresh_from_db()
        self.assertEqual(resident.first_name, "Ana")

    def test_bhw_cannot_activate_resident(self):
        resident = Resident.objects.create(
            first_name="Juan",
            last_name="Cruz",
            status="PENDING",
        )

        bhw = make_user("resident_activate_bhw", "BHW")
        self.client.force_login(bhw)

        response = self.client.post(
            reverse("resident_activate", args=[resident.pk])
        )

        self.assertEqual(response.status_code, 403)

        resident.refresh_from_db()
        self.assertEqual(resident.status, "PENDING")

    def test_bhw_cannot_deactivate_resident(self):
        resident = Resident.objects.create(
            first_name="Maria",
            last_name="Santos",
            status="ACTIVE",
        )

        bhw = make_user("resident_deactivate_bhw", "BHW")
        self.client.force_login(bhw)

        response = self.client.post(
            reverse("resident_deactivate", args=[resident.pk])
        )

        self.assertEqual(response.status_code, 403)

        resident.refresh_from_db()
        self.assertEqual(resident.status, "ACTIVE")

class CertificateWorkflowTests(TestCase):
    def setUp(self):
        self.secretary = make_user("secretary", "Barangay Secretary")
        self.treasurer = make_user("treasurer-cert", "Barangay Treasurer")
        self.admin = make_user("admin-cert", "System Administrator")
        self.bhw = make_user("bhw-certificate", "BHW")

        self.resident = Resident.objects.create(
            first_name="Juan",
            last_name="Dela Cruz",
            status="ACTIVE",
        )

        self.request_obj = CertificateRequest.objects.create(
            resident=self.resident,
            certificate_type="RESIDENCY",
            purpose="Employment",
            fee_amount=Decimal("50.00"),
            requested_by=self.secretary,
        )

    def transition(self, action, user=None, data=None):
        self.client.force_login(user or self.secretary)
        return self.client.post(
            reverse("certificate_transition", args=[self.request_obj.pk, action]),
            data=data or {},
        )
    def test_certificate_must_be_approved_before_issue(self):
        with self.assertRaises(ValueError):
            self.request_obj.issue(self.secretary)

    def test_workflow_requires_post(self):
        self.client.force_login(self.treasurer)
        response = self.client.get(
            reverse("certificate_transition", args=[self.request_obj.pk, "review"])
        )
        self.assertEqual(response.status_code, 405)

    def test_treasurer_can_review_and_approve(self):
        self.assertEqual(self.transition("review", self.treasurer).status_code, 302)
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.status, "REVIEW")
        self.assertEqual(
            self.transition(
                "approve",
                self.treasurer,
                {
                    "payment_confirmed": "yes",
                    "fee_amount": "50.00",
                },
            ).status_code,
            302,
        )
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.status, "APPROVED")
        self.assertEqual(self.request_obj.approved_by, self.treasurer)

    def test_secretary_cannot_approve_certificate(self):
        self.assertEqual(self.transition("review").status_code, 403)
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.status, "SUBMITTED")

    def test_admin_cannot_approve_without_treasurer_group(self):
        self.assertEqual(self.transition("review", self.admin).status_code, 403)
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.status, "SUBMITTED")

    def test_secretary_can_issue_after_treasurer_approval(self):
        self.request_obj.status = "APPROVED"
        self.request_obj.approved_by = self.treasurer
        self.request_obj.save(update_fields=["status", "approved_by"])

        self.assertEqual(self.transition("issue").status_code, 302)
        self.request_obj.refresh_from_db()

        self.assertEqual(self.request_obj.status, "ISSUED")
        self.assertTrue(self.request_obj.serial_number.startswith("BIMS-"))
        self.assertIsNotNone(self.request_obj.issued_at)

    def test_invalid_transition_does_not_issue_certificate(self):
        self.assertEqual(self.transition("issue").status_code, 302)
        self.request_obj.refresh_from_db()

        self.assertEqual(self.request_obj.status, "SUBMITTED")
        self.assertFalse(self.request_obj.serial_number)

    def test_secretary_can_create_certificate_request(self):
        self.client.force_login(self.secretary)
        response = self.client.post(
            reverse("certificate_create"),
            {
                "resident": self.resident.pk,
                "certificate_type": "RESIDENCY",
                "purpose": "School requirement",
                "fee_amount": "50.00",
                "notes": "",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            CertificateRequest.objects.filter(
                resident=self.resident,
                purpose="School requirement",
                requested_by=self.secretary,
            ).exists()
        )

    def test_bhw_cannot_view_certificates(self):
        self.client.force_login(self.bhw)
        self.assertEqual(self.client.get(reverse("certificates")).status_code, 403)

    def test_authorized_user_can_print_issued_certificate(self):
        self.request_obj.status = "ISSUED"
        self.request_obj.approved_by = self.treasurer
        self.request_obj.serial_number = f"BIMS-TEST-{self.request_obj.pk}"
        self.request_obj.save(
            update_fields=["status", "approved_by", "serial_number"]
        )

        self.client.force_login(self.secretary)
        response = self.client.get(
            reverse("certificate_print", args=[self.request_obj.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.request_obj.serial_number)
        self.assertContains(response, "Juan")
        self.assertContains(response, "Dela Cruz")

    def test_unissued_certificate_cannot_be_printed(self):
        self.client.force_login(self.secretary)
        response = self.client.get(
            reverse("certificate_print", args=[self.request_obj.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_bhw_cannot_print_certificate(self):
        self.request_obj.status = "ISSUED"
        self.request_obj.serial_number = f"BIMS-TEST-{self.request_obj.pk}"
        self.request_obj.save(update_fields=["status", "serial_number"])

        self.client.force_login(self.bhw)
        response = self.client.get(
            reverse("certificate_print", args=[self.request_obj.pk])
        )
        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_is_redirected_from_print_view(self):
        response = self.client.get(
            reverse("certificate_print", args=[self.request_obj.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)
    def create_resident_account(self, user, resident, status="APPROVED"):
        from .models import ResidentAccountApplication

        return ResidentAccountApplication.objects.create(
            user=user,
            resident=resident,
            birth_date=date(1990, 1, 1),
            contact_number="09123456789",
            address="Test Barangay",
            status=status,
        )

    def test_resident_can_view_only_own_certificate_requests(self):
        from .models import ResidentAccountApplication

        resident_user = make_user("resident-cert-owner")
        other_user = make_user("resident-cert-other")

        other_resident = Resident.objects.create(
            first_name="Maria",
            last_name="Santos",
            status="ACTIVE",
        )

        self.create_resident_account(resident_user, self.resident)
        self.create_resident_account(other_user, other_resident)

        own_certificate = CertificateRequest.objects.create(
            resident=self.resident,
            certificate_type="RESIDENCY",
            purpose="Employment",
            requested_by=resident_user,
        )

        other_certificate = CertificateRequest.objects.create(
            resident=other_resident,
            certificate_type="INDIGENCY",
            purpose="School requirement",
            requested_by=other_user,
        )

        self.client.force_login(resident_user)
        response = self.client.get(reverse("resident_certificate_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, own_certificate.purpose)
        self.assertNotContains(response, other_certificate.purpose)

    def test_unapproved_resident_account_cannot_view_certificates(self):
        resident_user = make_user("resident-cert-pending")
        self.create_resident_account(
            resident_user,
            self.resident,
            status="PENDING",
        )

        self.client.force_login(resident_user)
        response = self.client.get(reverse("resident_certificate_list"))

        self.assertEqual(response.status_code, 404)

    def test_resident_certificate_request_ignores_spoofed_fields(self):
        resident_user = make_user("resident-cert-submit")
        self.create_resident_account(resident_user, self.resident)

        other_resident = Resident.objects.create(
            first_name="Pedro",
            last_name="Reyes",
            status="ACTIVE",
        )

        self.client.force_login(resident_user)

        response = self.client.post(
            reverse("resident_certificate_create"),
            {
                "certificate_type": "RESIDENCY",
                "purpose": "Employment",
                "resident": other_resident.pk,
                "status": "ISSUED",
                "fee_amount": "9999.00",
                "serial_number": "FAKE-SERIAL",
            },
        )

        self.assertEqual(response.status_code, 302)

        certificate = CertificateRequest.objects.get(
            requested_by=resident_user,
            purpose="Employment",
        )

        self.assertEqual(certificate.resident, self.resident)
        self.assertEqual(certificate.status, "SUBMITTED")
        self.assertEqual(certificate.fee_amount, Decimal("0.00"))
        self.assertIsNone(certificate.serial_number)
        self.assertIsNone(certificate.approved_by)
        self.assertIsNone(certificate.issued_at)

    def test_resident_cannot_access_certificate_receipt(self):
        resident_user = make_user("resident-cert-receipt")
        self.create_resident_account(resident_user, self.resident)

        self.request_obj.payment_received_at = timezone.now()
        self.request_obj.payment_received_by = self.treasurer
        self.request_obj.receipt_number = "BIMS-OR-TEST-000001"
        self.request_obj.save()

        self.client.force_login(resident_user)
        response = self.client.get(
            reverse("certificate_receipt", args=[self.request_obj.pk])
        )

        self.assertEqual(response.status_code, 403)

    def test_treasurer_can_view_paid_certificate_receipt(self):
        self.request_obj.payment_received_at = timezone.now()
        self.request_obj.payment_received_by = self.treasurer
        self.request_obj.receipt_number = "BIMS-OR-TEST-000002"
        self.request_obj.save()

        self.client.force_login(self.treasurer)
        response = self.client.get(
            reverse("certificate_receipt", args=[self.request_obj.pk])
        )

        self.assertEqual(response.status_code, 200)

    def test_unpaid_certificate_receipt_cannot_be_viewed(self):
        self.client.force_login(self.treasurer)

        response = self.client.get(
            reverse("certificate_receipt", args=[self.request_obj.pk])
        )

        self.assertEqual(response.status_code, 404)


class FinancialControlsTests(TestCase):
    def setUp(self):
        self.treasurer = make_user(
            "treasurer",
            "Barangay Treasurer"
        )
        self.checker = make_user(
            "punong",
            "Punong Barangay"
        )

        self.transaction = FinancialTransaction.objects.create(
            transaction_date=date(2026, 10, 20),
            kind="COLLECTION",
            description="Test collection",
            amount=Decimal("250.00"),
            entered_by=self.treasurer,
            status="DRAFT",
        )

    def transition(self, user, action, data=None):
        self.client.force_login(user)

        payload = data.copy() if data else {}

        if action == "void":
            payload.setdefault(
                "void_reason",
                "Test reason for voiding this transaction."
            )

        return self.client.post(
            reverse(
                "transaction_transition",
                args=[self.transaction.pk, action]
            ),
            data=payload
        )

    def test_transaction_form_does_not_allow_status_or_approver_fields(self):
        form = TransactionForm()

        self.assertNotIn("status", form.fields)
        self.assertNotIn("approved_by", form.fields)

    def test_transaction_creation_forces_draft_even_if_client_posts_status(self):
        self.client.force_login(self.treasurer)

        response = self.client.post(
            reverse("transaction_create"),
            {
                "transaction_date": "2026-10-20",
                "kind": "COLLECTION",
                "collection_category": "DONATION",
                "description": "Form test",
                "amount": "75.00",
                "receipt_reference": "RCPT-TEST",
                "status": "POSTED",
                "approved_by": str(self.checker.pk),
            }
        )

        self.assertRedirects(
            response,
            reverse("finance")
        )

        created = FinancialTransaction.objects.get(
            description="Form test"
        )

        self.assertEqual(created.status, "DRAFT")
        self.assertIsNone(created.approved_by)
        self.assertEqual(created.entered_by, self.treasurer)

    def test_bhw_cannot_create_financial_transaction(self):
        self.client.force_login(
            make_user("bhw-entry", "BHW")
        )

        response = self.client.post(
            reverse("transaction_create"),
            {
                "transaction_date": "2026-10-20",
                "kind": "COLLECTION",
                "description": "Unauthorized",
                "amount": "75.00",
                "receipt_reference": "RCPT-NO",
            }
        )

        self.assertEqual(response.status_code, 403)

        self.assertFalse(
            FinancialTransaction.objects.filter(
                description="Unauthorized"
            ).exists()
        )

    def test_enterer_cannot_approve_own_transaction(self):
        self.transition(self.treasurer, "post")

        self.transaction.refresh_from_db()

        self.assertEqual(self.transaction.status, "DRAFT")
        self.assertIsNone(self.transaction.approved_by)

    def test_different_authorized_checker_can_post_transaction(self):
        self.transition(self.checker, "post")

        self.transaction.refresh_from_db()

        self.assertEqual(self.transaction.status, "POSTED")
        self.assertEqual(
            self.transaction.approved_by,
            self.checker
        )

        self.assertTrue(
            AuditLog.objects.filter(
                action="POST",
                object_id=str(self.transaction.pk)
            ).exists()
        )

    def test_unprivileged_user_cannot_view_finance(self):
        self.client.force_login(
            make_user("bhw-finance", "BHW")
        )

        response = self.client.get(
            reverse("finance")
        )

        self.assertEqual(response.status_code, 403)

    def test_reconcile_requires_posted_transaction(self):
        self.transition(self.checker, "reconcile")

        self.transaction.refresh_from_db()

        self.assertEqual(self.transaction.status, "DRAFT")

    def test_posted_transaction_can_be_reconciled(self):
        self.transaction.status = "POSTED"
        self.transaction.approved_by = self.checker
        self.transaction.save()

        self.transition(self.treasurer, "reconcile")

        self.transaction.refresh_from_db()

        self.assertEqual(
            self.transaction.status,
            "RECONCILED"
        )

        self.assertTrue(
            AuditLog.objects.filter(
                action="RECONCILE",
                object_id=str(self.transaction.pk)
            ).exists()
        )

    def test_reconciled_transaction_cannot_be_voided(self):
        self.transaction.status = "RECONCILED"
        self.transaction.save()

        self.transition(self.checker, "void")

        self.transaction.refresh_from_db()

        self.assertEqual(
            self.transaction.status,
            "RECONCILED"
        )

    def test_treasurer_cannot_post_transaction(self):
        response = self.transition(
            self.treasurer,
            "post"
        )

        self.assertEqual(response.status_code, 403)

        self.transaction.refresh_from_db()

        self.assertEqual(self.transaction.status, "DRAFT")
        self.assertIsNone(self.transaction.approved_by)

    def test_punong_barangay_cannot_reconcile_transaction(self):
        self.transaction.status = "POSTED"
        self.transaction.approved_by = self.checker
        self.transaction.save()

        self.transition(self.checker, "reconcile")

        self.transaction.refresh_from_db()

        self.assertEqual(
            self.transaction.status,
            "POSTED"
        )

    def test_authorized_checker_can_void_draft_transaction(self):
        response = self.transition(
            self.checker,
            "void"
        )

        self.assertRedirects(
            response,
            reverse("finance")
        )

        self.transaction.refresh_from_db()

        self.assertEqual(
            self.transaction.status,
            "VOID"
        )

        self.assertTrue(
            AuditLog.objects.filter(
                actor=self.checker,
                action="VOID",
                object_id=str(self.transaction.pk)
            ).exists()
        )

    def test_bhw_cannot_change_transaction_status(self):
        bhw = make_user(
            "bhw-transition",
            "BHW"
        )

        response = self.transition(
            bhw,
            "post"
        )

        self.assertEqual(response.status_code, 403)

        self.transaction.refresh_from_db()

        self.assertEqual(
            self.transaction.status,
            "DRAFT"
        )

class HealthProfileAccessTests(TestCase):

    def setUp(self):
        self.bhw = make_user("health_bhw_test", "BHW")
        self.admin = make_user(
            "health_admin_test",
            "System Administrator",
        )
        self.secretary = make_user(
            "health_secretary_test",
            "Barangay Secretary",
        )

        self.resident = Resident.objects.create(
            first_name="Maria",
            last_name="Santos",
            status="ACTIVE",
        )

    def test_system_administrator_can_view_health_profiles(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("health_profiles"))

        self.assertEqual(response.status_code, 200)

    def test_bhw_can_create_health_profile(self):
        self.client.force_login(self.bhw)

        response = self.client.post(
            reverse("health_create"),
            {
                "resident": self.resident.pk,
                "blood_type": "O+",
                "allergies": "Penicillin",
                "chronic_conditions": "None",
                "nutrition_status": "Normal",
                "vaccination_notes": "Updated",
                "emergency_contact": "09123456789",
            },
        )

        self.assertRedirects(
            response,
            reverse("health_profiles"),
        )

        profile = HealthProfile.objects.get(
            resident=self.resident,
        )

        self.assertEqual(profile.updated_by, self.bhw)
        self.assertEqual(profile.blood_type, "O+")
        self.assertTrue(
            AuditLog.objects.filter(
                actor=self.bhw,
                action="CREATE",
                model_name="HealthProfile",
                object_id=str(profile.pk),
            ).exists()
        )

    def test_secretary_cannot_create_health_profile(self):
        self.client.force_login(self.secretary)

        response = self.client.post(
            reverse("health_create"),
            {
                "resident": self.resident.pk,
                "blood_type": "O+",
            },
        )

        self.assertEqual(response.status_code, 403)

        self.assertFalse(
            HealthProfile.objects.filter(
                resident=self.resident,
            ).exists()
        )

    def test_health_form_does_not_allow_client_to_assign_updated_by(self):
        form = HealthProfileForm()

        self.assertNotIn("updated_by", form.fields)

class IntegratedModulesTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_user(username="secretary",password="Test-password-123")
        self.group=Group.objects.create(name="Barangay Secretary")
        self.user.groups.add(self.group)
    def test_public_portal_loads_without_login(self):
        response=self.client.get(reverse("public_portal")); self.assertEqual(response.status_code,200)
    def test_public_ticket_submission_generates_reference(self):
        response=self.client.post(reverse("public_ticket_create"),{"reporter_name":"Test Reporter","contact_number":"000","category":"Noise","location":"Purok 1","description":"Test report"})
        self.assertEqual(response.status_code,302); self.assertEqual(PublicIncidentTicket.objects.count(),1); self.assertTrue(PublicIncidentTicket.objects.first().ticket_number.startswith("PUB-"))
    def test_secretary_can_view_households(self):
        self.client.login(username="secretary",password="Test-password-123"); self.assertEqual(self.client.get(reverse("households")).status_code,200)
    def test_bhw_only_health_view_denies_secretary(self):
        self.client.login(username="secretary",password="Test-password-123"); self.assertEqual(self.client.get(reverse("health_profiles")).status_code,403)
    def test_treasury_transaction_starts_as_draft(self):
        self.client.login(username="secretary",password="Test-password-123")
        self.assertEqual(self.client.get(reverse("finance")).status_code,403)
    def test_resident_duplicate_is_rejected(self):
        Resident.objects.create(first_name="Ana",last_name="Santos",birth_date=date(1990,1,1))
        self.client.login(username="secretary",password="Test-password-123")
        response=self.client.post(reverse("resident_create"),{"first_name":"Ana","middle_name":"","last_name":"Santos","suffix":"","birth_date":"1990-01-01","sex":"","household_no":"","sitio_purok":"","address":"","contact_number":"","status":"PENDING","notes":""})
        self.assertEqual(Resident.objects.filter(first_name="Ana",last_name="Santos",birth_date=date(1990,1,1)).count(),1)
class IncidentWorkflowSecurityTests(TestCase):

    def setUp(self):
        self.secretary = make_user(
            "incident_secretary",
            "Barangay Secretary"
        )
        self.tanod = make_user(
            "incident_tanod",
            "Barangay Tanod"
        )
        self.admin = make_user(
            "incident_admin",
            "System Administrator"
        )
        self.punong = make_user(
            "incident_punong",
            "Punong Barangay"
        )
        self.other_user = make_user(
            "incident_other_user"
        )

        self.create_url = reverse("incident_create")
        self.list_url = reverse("incidents")

        self.valid_data = {
            "category": "Noise Complaint",
            "location": "Purok 1",
            "description": "Test incident report",
            "action_taken": "",
            "incident_date": timezone.localtime().strftime(
                "%Y-%m-%dT%H:%M"
            ),
        }

    def test_unauthorized_user_cannot_create_incident(self):
        self.client.force_login(self.other_user)

        response = self.client.get(self.create_url)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Incident.objects.count(), 0)
    def test_secretary_can_create_incident(self):
        self.client.force_login(self.secretary)

        response = self.client.post(
            self.create_url,
            self.valid_data
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Incident.objects.count(), 1)

        incident = Incident.objects.first()

        self.assertEqual(incident.reported_by, self.secretary)
        self.assertEqual(incident.status, "OPEN")
        self.assertTrue(incident.confidential)
    def test_tanod_can_create_incident(self):
        self.client.force_login(self.tanod)

        response = self.client.post(
            self.create_url,
            self.valid_data
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Incident.objects.count(), 1)

    def test_incident_defaults_to_open_and_confidential(self):
        self.client.force_login(self.secretary)

        self.client.post(
            self.create_url,
            self.valid_data
        )

        incident = Incident.objects.first()

        self.assertEqual(incident.status, "OPEN")
        self.assertTrue(incident.confidential)

    def test_tanod_cannot_assign_incident_to_another_user(self):
        self.client.force_login(self.tanod)

        data = {
            **self.valid_data,
            "assigned_to": self.other_user.pk,
        }

        self.client.post(self.create_url, data)

        incident = Incident.objects.first()

        self.assertIsNotNone(incident)
        self.assertIsNone(incident.assigned_to)

    def test_secretary_can_assign_incident(self):
        self.client.force_login(self.secretary)

        data = {
            **self.valid_data,
            "assigned_to": self.tanod.pk,
        }

        self.client.post(self.create_url, data)

        incident = Incident.objects.first()

        self.assertIsNotNone(incident)
        self.assertEqual(incident.assigned_to, self.tanod)
    def test_secretary_can_view_another_users_confidential_incident(self):
        reporter = make_user(
            "incident_private_reporter",
            "Barangay Tanod"
        )

        private_incident = Incident.objects.create(
            category="Private Complaint",
            location="Purok 2",
            description="Confidential incident",
            reported_by=reporter,
            confidential=True,
        )

        self.client.force_login(self.secretary)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Private Complaint"
        )
    def test_secretary_can_view_own_confidential_incident(self):
        Incident.objects.create(
            category="Secretary Private Report",
            location="Purok 3",
            description="My confidential report",
            reported_by=self.secretary,
            confidential=True,
        )

        self.client.force_login(self.secretary)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Secretary Private Report"
        )

    def test_punong_barangay_can_view_all_confidential_incidents(self):
        reporter = make_user(
            "incident_private_reporter_2",
            "Barangay Tanod"
        )

        Incident.objects.create(
            category="Executive Confidential Report",
            location="Purok 4",
            description="Private report",
            reported_by=reporter,
            confidential=True,
        )

        self.client.force_login(self.punong)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Executive Confidential Report"
        )

    def test_tanod_cannot_view_another_users_confidential_incident(self):
        reporter = make_user(
            "incident_private_reporter_3",
            "Barangay Secretary"
        )

        Incident.objects.create(
            category="Secret Tanod Test",
            location="Purok 5",
            description="Private report",
            reported_by=reporter,
            confidential=True,
        )

        self.client.force_login(self.tanod)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(
            response,
            "Secret Tanod Test"
        )
    def create_incident(self, assigned_to=None, status="OPEN"):
        return Incident.objects.create(
            category="Noise Complaint",
            location="Purok 1",
            description="Test incident",
            reported_by=self.secretary,
            assigned_to=assigned_to,
            status=status,
            confidential=True,
        )

    def transition_url(self, incident, action):
        return reverse(
            "incident_transition",
            kwargs={"pk": incident.pk, "action": action},
        )

    def test_assigned_tanod_can_start_incident(self):
        incident = self.create_incident(
            assigned_to=self.tanod,
            status="OPEN",
        )

        self.client.force_login(self.tanod)
        response = self.client.post(
            self.transition_url(incident, "start")
        )

        incident.refresh_from_db()
        self.assertEqual(incident.status, "IN_PROGRESS")
        self.assertEqual(response.status_code, 302)

    def test_unassigned_tanod_cannot_start_incident(self):
        incident = self.create_incident(
            assigned_to=self.other_user,
            status="OPEN",
        )

        self.client.force_login(self.tanod)
        response = self.client.post(
            self.transition_url(incident, "start")
        )

        incident.refresh_from_db()
        self.assertEqual(incident.status, "OPEN")
        self.assertEqual(response.status_code, 403)

    def test_tanod_cannot_refer_incident(self):
        incident = self.create_incident(
            assigned_to=self.tanod,
            status="IN_PROGRESS",
        )

        self.client.force_login(self.tanod)
        response = self.client.post(
            self.transition_url(incident, "refer")
        )

        incident.refresh_from_db()
        self.assertEqual(incident.status, "IN_PROGRESS")
        self.assertEqual(response.status_code, 403)

    def test_tanod_cannot_close_incident(self):
        incident = self.create_incident(
            assigned_to=self.tanod,
            status="IN_PROGRESS",
        )

        self.client.force_login(self.tanod)
        response = self.client.post(
            self.transition_url(incident, "close")
        )

        incident.refresh_from_db()
        self.assertEqual(incident.status, "IN_PROGRESS")
        self.assertEqual(response.status_code, 403)

    def test_secretary_can_refer_incident(self):
        incident = self.create_incident(status="IN_PROGRESS")

        self.client.force_login(self.secretary)
        response = self.client.post(
            self.transition_url(incident, "refer")
        )

        incident.refresh_from_db()
        self.assertEqual(incident.status, "REFERRED")
        self.assertEqual(response.status_code, 302)

    def test_punong_barangay_can_close_incident(self):
        incident = self.create_incident(status="IN_PROGRESS")

        self.client.force_login(self.punong)
        response = self.client.post(
            self.transition_url(incident, "close")
        )

        incident.refresh_from_db()
        self.assertEqual(incident.status, "CLOSED")
        self.assertEqual(response.status_code, 302)

    def test_management_can_reopen_closed_incident(self):
        incident = self.create_incident(status="CLOSED")

        self.client.force_login(self.admin)
        response = self.client.post(
            self.transition_url(incident, "reopen")
        )

        incident.refresh_from_db()
        self.assertEqual(incident.status, "IN_PROGRESS")
        self.assertEqual(response.status_code, 302)

    def test_transition_requires_post(self):
        incident = self.create_incident(status="OPEN")

        self.client.force_login(self.secretary)
        response = self.client.get(
            self.transition_url(incident, "start")
        )

        incident.refresh_from_db()
        self.assertEqual(response.status_code, 405)
        self.assertEqual(incident.status, "OPEN")

    def test_transition_creates_audit_log(self):
        incident = self.create_incident(status="IN_PROGRESS")

        self.client.force_login(self.secretary)
        self.client.post(
            self.transition_url(incident, "refer")
        )

        self.assertTrue(
            AuditLog.objects.filter(
                actor=self.secretary,
                action="REFER",
                model_name="Incident",
                object_id=str(incident.pk),
            ).exists()
        )
    def test_assigned_tanod_can_update_progress(self):
        incident = self.create_incident(
            assigned_to=self.tanod,
            status="IN_PROGRESS",
        )

        self.client.force_login(self.tanod)

        response = self.client.post(
            reverse(
                "incident_update_progress",
                kwargs={"pk": incident.pk},
            ),
            {"action_taken": "Visited the location and interviewed witnesses."},
        )

        incident.refresh_from_db()

        self.assertEqual(
            incident.action_taken,
            "Visited the location and interviewed witnesses.",
        )
        self.assertEqual(response.status_code, 302)

    def test_unassigned_tanod_cannot_update_progress(self):
        incident = self.create_incident(
            assigned_to=self.other_user,
            status="IN_PROGRESS",
        )

        self.client.force_login(self.tanod)

        response = self.client.post(
            reverse(
                "incident_update_progress",
                kwargs={"pk": incident.pk},
            ),
            {"action_taken": "Unauthorized update"},
        )

        incident.refresh_from_db()

        self.assertEqual(incident.action_taken, "")
        self.assertEqual(response.status_code, 403)

    def test_secretary_can_update_any_incident_progress(self):
        incident = self.create_incident(
            assigned_to=self.other_user,
            status="IN_PROGRESS",
        )

        self.client.force_login(self.secretary)

        response = self.client.post(
            reverse(
                "incident_update_progress",
                kwargs={"pk": incident.pk},
            ),
            {"action_taken": "Management reviewed the incident."},
        )

        incident.refresh_from_db()

        self.assertEqual(
            incident.action_taken,
            "Management reviewed the incident.",
        )
        self.assertEqual(response.status_code, 302)

    def test_progress_update_creates_audit_log(self):
        incident = self.create_incident(
            assigned_to=self.tanod,
            status="IN_PROGRESS",
        )

        self.client.force_login(self.tanod)

        self.client.post(
            reverse(
                "incident_update_progress",
                kwargs={"pk": incident.pk},
            ),
            {"action_taken": "Responded to the complaint."},
        )

        self.assertTrue(
            AuditLog.objects.filter(
                actor=self.tanod,
                action="UPDATE_PROGRESS",
                model_name="Incident",
                object_id=str(incident.pk),
            ).exists()
        )

    def test_progress_update_requires_post(self):
        incident = self.create_incident(
            assigned_to=self.tanod,
            status="IN_PROGRESS",
        )

        self.client.force_login(self.tanod)

        response = self.client.get(
            reverse(
                "incident_update_progress",
                kwargs={"pk": incident.pk},
            )
        )

        self.assertEqual(response.status_code, 405)
    def test_secretary_can_assign_incident_to_tanod(self):
        incident = self.create_incident(status="OPEN")

        self.client.force_login(self.secretary)

        response = self.client.post(
            reverse("incident_assign", kwargs={"pk": incident.pk}),
            {"assigned_to": self.tanod.pk},
        )

        incident.refresh_from_db()

        self.assertEqual(incident.assigned_to_id, self.tanod.pk)
        self.assertEqual(response.status_code, 302)

    def test_tanod_cannot_assign_incident(self):
        incident = self.create_incident(status="OPEN")

        self.client.force_login(self.tanod)

        response = self.client.post(
            reverse("incident_assign", kwargs={"pk": incident.pk}),
            {"assigned_to": self.other_user.pk},
        )

        incident.refresh_from_db()

        self.assertIsNone(incident.assigned_to_id)
        self.assertEqual(response.status_code, 403)

    def test_assignment_rejects_non_tanod_user(self):
        incident = self.create_incident(status="OPEN")

        self.client.force_login(self.secretary)

        response = self.client.post(
            reverse("incident_assign", kwargs={"pk": incident.pk}),
            {"assigned_to": self.other_user.pk},
        )

        incident.refresh_from_db()

        self.assertIsNone(incident.assigned_to_id)
        self.assertEqual(response.status_code, 404)

    def test_assignment_rejects_inactive_tanod(self):
        inactive_tanod = make_user(
            "inactive_incident_tanod",
            "Barangay Tanod",
        )
        inactive_tanod.is_active = False
        inactive_tanod.save()

        incident = self.create_incident(status="OPEN")

        self.client.force_login(self.secretary)

        response = self.client.post(
            reverse("incident_assign", kwargs={"pk": incident.pk}),
            {"assigned_to": inactive_tanod.pk},
        )

        incident.refresh_from_db()

        self.assertIsNone(incident.assigned_to_id)
        self.assertEqual(response.status_code, 404)

    def test_assignment_creates_audit_log(self):
        incident = self.create_incident(status="OPEN")

        self.client.force_login(self.secretary)

        self.client.post(
            reverse("incident_assign", kwargs={"pk": incident.pk}),
            {"assigned_to": self.tanod.pk},
        )

        self.assertTrue(
            AuditLog.objects.filter(
                actor=self.secretary,
                action="ASSIGN",
                model_name="Incident",
                object_id=str(incident.pk),
            ).exists()
        )
class DashboardPermissionTests(TestCase):
    def test_secretary_can_see_add_resident_button(self):
        user = make_user("dashboard-secretary", "Barangay Secretary")
        self.client.force_login(user)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_add_resident"])

    def test_bhw_cannot_see_add_resident_button(self):
        user = make_user("dashboard-bhw", "BHW")
        self.client.force_login(user)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["can_add_resident"])

    def test_secretary_cannot_view_audit_activity(self):
        user = make_user("audit-secretary", "Barangay Secretary")
        self.client.force_login(user)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["can_view_audit"])

    def test_punong_barangay_can_view_audit_activity(self):
        user = make_user("audit-punong", "Punong Barangay")
        self.client.force_login(user)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_view_audit"])

class SensitiveViewPermissionTests(TestCase):
    def test_secretary_cannot_open_audit_log(self):
        user = make_user("security-secretary", "Barangay Secretary")
        self.client.force_login(user)

        response = self.client.get(reverse("audit_log"))

        self.assertEqual(response.status_code, 403)

    def test_punong_barangay_can_open_audit_log(self):
        user = make_user("security-punong", "Punong Barangay")
        self.client.force_login(user)

        response = self.client.get(reverse("audit_log"))

        self.assertEqual(response.status_code, 200)

    def test_secretary_cannot_open_restricted_health_profiles(self):
        user = make_user("security-health", "Barangay Secretary")
        self.client.force_login(user)

        response = self.client.get(reverse("health_profiles"))

        self.assertEqual(response.status_code, 403)

    def test_bhw_can_open_restricted_health_profiles(self):
        user = make_user("security-bhw", "BHW")
        self.client.force_login(user)

        response = self.client.get(reverse("health_profiles"))

        self.assertEqual(response.status_code, 200)

    def test_bhw_cannot_open_finance_page(self):
        user = make_user("security-finance", "BHW")
        self.client.force_login(user)

        response = self.client.get(reverse("finance"))

        self.assertEqual(response.status_code, 403)

    def test_bhw_cannot_open_resident_applications(self):
        user = make_user("security-applications", "BHW")
        self.client.force_login(user)

        response = self.client.get(reverse("resident_application_list"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

class ArchiveIntegrityTests(TestCase):
    def setUp(self):
        self.user = make_user("archive-secretary", "Barangay Secretary")
        self.client.force_login(self.user)

        self.secret = "test-archive-key-for-tests-only"

        self.snapshot = {
            "id": "TEST-001",
            "first_name": "Sample",
            "last_name": "Resident",
            "status": "INACTIVE",
        }

    def make_signature(self, snapshot):
        payload = json.dumps(
            snapshot,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()

        return hmac.new(
            self.secret.encode(),
            payload,
            hashlib.sha256,
        ).hexdigest()


    @override_settings(ARCHIVE_HMAC_KEY="test-archive-key-for-tests-only")
    def test_valid_archive_signature_passes_verification(self):
        ArchiveRecord.objects.create(
            source_model="Resident",
            source_pk="TEST-001",
            record_snapshot=self.snapshot,
            archived_by=self.user,
            hmac_sha256=self.make_signature(self.snapshot),
            reason="Test archive",
        )

        response = self.client.post(reverse("verify_archives"))

        self.assertRedirects(response, reverse("archives"))
        self.assertEqual(len(response.wsgi_request._messages), 1)

        messages = [str(message) for message in response.wsgi_request._messages]
        self.assertTrue(any(
            "1 checked, 1 valid, 0 failed" in message
            for message in messages
        ))


    @override_settings(ARCHIVE_HMAC_KEY="test-archive-key-for-tests-only")
    def test_tampered_snapshot_fails_verification(self):
        record = ArchiveRecord.objects.create(
            source_model="Resident",
            source_pk="TEST-002",
            record_snapshot=self.snapshot,
            archived_by=self.user,
            hmac_sha256=self.make_signature(self.snapshot),
            reason="Test archive",
        )

        record.record_snapshot = {
            **self.snapshot,
            "last_name": "Changed",
        }
        record.save(update_fields=["record_snapshot"])

        response = self.client.post(reverse("verify_archives"))

        self.assertRedirects(response, reverse("archives"))

        messages = [str(message) for message in response.wsgi_request._messages]
        self.assertTrue(any(
            "1 checked, 0 valid, 1 failed" in message
            for message in messages
        ))

        record.refresh_from_db()
        self.assertEqual(record.record_snapshot["last_name"], "Changed")

    def test_archive_verification_requires_post(self):
        response = self.client.get(reverse("verify_archives"))
        self.assertEqual(response.status_code, 405)

    def test_bhw_cannot_verify_archives(self):
        viewer = make_user("archive-bhw", "BHW")
        self.client.force_login(viewer)

        response = self.client.post(reverse("verify_archives"))

        self.assertEqual(response.status_code, 403)

@override_settings(ARCHIVE_HMAC_KEY="test-archive-key-for-tests-only")
class ArchiveRestorationTests(TestCase):
    def setUp(self):
        self.user = make_user(
            "restore-secretary",
            "Barangay Secretary",
        )
        self.client.force_login(self.user)
        self.secret = "test-archive-key-for-tests-only"

        # Create a dedicated test resident that is already archived.
        self.resident = Resident.objects.create(
            first_name="RestoreTest",
            middle_name="",
            last_name="TestResident",
            suffix="",
            birth_date=None,
            sex="",
            household_no="RESTORE-TEST-001",
            sitio_purok="TEST ONLY",
            address="TEST DATA ONLY",
            contact_number="",
            status="ARCHIVED",
            notes="Automated archive restoration test.",
        )

        # This represents the original values before archiving.
        self.snapshot = {
            "id": str(self.resident.pk),
            "first_name": "RestoreTest",
            "middle_name": "",
            "last_name": "TestResident",
            "suffix": "",
            "birth_date": "None",
            "sex": "",
            "household_no": "RESTORE-TEST-001",
            "sitio_purok": "TEST ONLY",
            "address": "TEST DATA ONLY",
            "contact_number": "",
            "status": "INACTIVE",
            "notes": "Automated archive restoration test.",
            "created_by": "None",
            "created_by_id": None,
            "created_at": str(self.resident.created_at),
            "updated_at": str(self.resident.updated_at),
        }

        payload = json.dumps(
            self.snapshot,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()

        signature = hmac.new(
            self.secret.encode(),
            payload,
            hashlib.sha256,
        ).hexdigest()

        self.archive = ArchiveRecord.objects.create(
            source_model="Resident",
            source_pk=str(self.resident.pk),
            record_snapshot=self.snapshot,
            archived_by=self.user,
            hmac_sha256=signature,
            reason="Automated restoration test",
        )

    def test_restoration_restores_existing_archived_resident(self):
        response = self.client.post(
            reverse(
                "restore_archived_resident",
                args=[self.archive.pk],
            )
        )

        self.assertRedirects(response, reverse("archives"))

        self.resident.refresh_from_db()
        self.archive.refresh_from_db()

        self.assertEqual(self.resident.status, "INACTIVE")
        self.assertIsNotNone(self.archive.restored_at)
        self.assertEqual(self.archive.restored_by, self.user)

        self.assertEqual(
            AuditLog.objects.filter(
                action="RESTORE",
                model_name="Resident",
                object_id=str(self.resident.pk),
            ).count(),
            1,
        )

    def test_invalid_signature_blocks_restoration(self):
        self.archive.hmac_sha256 = "0" * 64
        self.archive.save(update_fields=["hmac_sha256"])

        response = self.client.post(
            reverse(
                "restore_archived_resident",
                args=[self.archive.pk],
            )
        )

        self.assertRedirects(response, reverse("archives"))

        self.resident.refresh_from_db()
        self.archive.refresh_from_db()

        self.assertEqual(self.resident.status, "ARCHIVED")
        self.assertIsNone(self.archive.restored_at)

        self.assertTrue(
            AuditLog.objects.filter(
                action="ARCHIVE_RESTORE_INTEGRITY_FAILURE",
                object_id=str(self.archive.pk),
            ).exists()
        )

    def test_bhw_cannot_restore_archived_resident(self):
        viewer = make_user("restore-bhw", "BHW")
        self.client.force_login(viewer)

        response = self.client.post(
            reverse(
                "restore_archived_resident",
                args=[self.archive.pk],
            )
        )

        self.assertEqual(response.status_code, 403)

        self.resident.refresh_from_db()
        self.archive.refresh_from_db()

        self.assertEqual(self.resident.status, "ARCHIVED")
        self.assertIsNone(self.archive.restored_at)

    def test_restored_archive_cannot_be_restored_twice(self):
        first_response = self.client.post(
            reverse(
                "restore_archived_resident",
                args=[self.archive.pk],
            )
        )

        self.assertRedirects(
            first_response,
            reverse("archives"),
        )

        second_response = self.client.post(
            reverse(
                "restore_archived_resident",
                args=[self.archive.pk],
            )
        )

        self.assertEqual(second_response.status_code, 404)

        self.assertEqual(
            AuditLog.objects.filter(
                action="RESTORE",
                model_name="Resident",
                object_id=str(self.resident.pk),
            ).count(),
            1,
        )

@override_settings(ARCHIVE_HMAC_KEY="test-archive-key-for-tests-only")
class ArchiveEligibilityTests(TestCase):
    def setUp(self):
        self.user = make_user(
            "eligibility-secretary",
            "Barangay Secretary",
        )
        self.client.force_login(self.user)

        self.cutoff = timezone.now() - timedelta(days=365)

    def make_resident(self, name, status, updated_at):
        resident = Resident.objects.create(
            first_name=name,
            middle_name="",
            last_name="ArchiveTest",
            suffix="",
            birth_date=None,
            sex="",
            household_no=f"TEST-{name}",
            sitio_purok="TEST ONLY",
            address="TEST DATA ONLY",
            contact_number="",
            status=status,
            notes="Automated archive eligibility test.",
        )

        Resident.objects.filter(pk=resident.pk).update(
            updated_at=updated_at,
        )
        return resident

    def archive_request(self):
        return self.client.post(
            reverse("archive_inactive_residents")
        )

    def test_old_inactive_resident_is_archived(self):
        resident = self.make_resident(
            "OldInactive",
            "INACTIVE",
            self.cutoff - timedelta(seconds=1),
        )

        response = self.archive_request()

        self.assertRedirects(response, reverse("archives"))

        resident.refresh_from_db()
        self.assertEqual(resident.status, "ARCHIVED")
        self.assertEqual(
            ArchiveRecord.objects.filter(
                source_model="Resident",
                source_pk=str(resident.pk),
            ).count(),
            1,
        )

    def test_recently_inactive_resident_is_not_archived(self):
        resident = self.make_resident(
            "RecentInactive",
            "INACTIVE",
            self.cutoff + timedelta(seconds=1),
        )

        self.archive_request()

        resident.refresh_from_db()
        self.assertEqual(resident.status, "INACTIVE")
        self.assertFalse(
            ArchiveRecord.objects.filter(
                source_model="Resident",
                source_pk=str(resident.pk),
            ).exists()
        )

    def test_active_resident_is_not_archived(self):
        resident = self.make_resident(
            "ActiveResident",
            "ACTIVE",
            self.cutoff - timedelta(days=30),
        )

        self.archive_request()

        resident.refresh_from_db()
        self.assertEqual(resident.status, "ACTIVE")
        self.assertFalse(
            ArchiveRecord.objects.filter(
                source_model="Resident",
                source_pk=str(resident.pk),
            ).exists()
        )

    def test_second_archive_run_does_not_duplicate_snapshot(self):
        resident = self.make_resident(
            "DuplicateTest",
            "INACTIVE",
            self.cutoff - timedelta(days=10),
        )

        self.archive_request()
        self.archive_request()

        resident.refresh_from_db()

        self.assertEqual(resident.status, "ARCHIVED")
        self.assertEqual(
            ArchiveRecord.objects.filter(
                source_model="Resident",
                source_pk=str(resident.pk),
            ).count(),
            1,
        )

class HouseholdDetailsTests(TestCase):
    def setUp(self):
        self.user = make_user("household_detail_user", "Barangay Secretary")
        self.client.force_login(self.user)

        self.household = Household.objects.create(
            household_no="HH-DETAIL-001",
            head_name="Maria Santos",
            sitio_purok="Purok 1",
            address="Sample Household Address",
        )

        self.member = Resident.objects.create(
            first_name="Juan",
            last_name="Santos",
            household_no="HH-DETAIL-001",
            status="ACTIVE",
        )

        self.other_member = Resident.objects.create(
            first_name="Pedro",
            last_name="Reyes",
            household_no="HH-DETAIL-002",
            status="ACTIVE",
        )

    def test_authorized_user_can_view_household_details(self):
        response = self.client.get(
            reverse("household_detail", args=[self.household.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "HH-DETAIL-001")
        self.assertContains(response, "Maria Santos")

    def test_delete_button_is_shown_for_empty_household(self):
        empty_household = Household.objects.create(
            household_no="HH-EMPTY-BUTTON",
            head_name="Empty Household",
        )

        response = self.client.get(
            reverse("household_detail", args=[empty_household.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Delete Household")
        self.assertContains(
            response,
            reverse("household_delete", args=[empty_household.pk]),
        )

    def test_delete_button_is_hidden_when_household_has_residents(self):
        response = self.client.get(
            reverse("household_detail", args=[self.household.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Delete Household")

    def test_household_details_show_only_assigned_members(self):
        response = self.client.get(
            reverse("household_detail", args=[self.household.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Juan")
        self.assertNotContains(response, "Pedro")

    def test_user_without_resident_view_permission_is_forbidden(self):
        bhw = make_user("household_detail_bhw", "BHW")
        self.client.force_login(bhw)

        response = self.client.get(
            reverse("household_detail", args=[self.household.pk])
        )

        self.assertEqual(response.status_code, 403)

    def test_empty_household_can_be_deleted_with_post(self):
        empty_household = Household.objects.create(
            household_no="HH-EMPTY-DELETE",
            head_name="Empty Household",
        )

        response = self.client.post(
            reverse("household_delete", args=[empty_household.pk])
        )

        self.assertRedirects(response, reverse("households"))
        self.assertFalse(
            Household.objects.filter(pk=empty_household.pk).exists()
        )

    def test_household_with_residents_cannot_be_deleted(self):
        response = self.client.post(
            reverse("household_delete", args=[self.household.pk])
        )

        self.assertRedirects(
            response,
            reverse("household_detail", args=[self.household.pk]),
        )
        self.assertTrue(
            Household.objects.filter(pk=self.household.pk).exists()
        )

    def test_user_without_write_permission_cannot_delete_household(self):
        viewer = make_user("household_delete_bhw", "BHW")
        self.client.force_login(viewer)

        empty_household = Household.objects.create(
            household_no="HH-FORBIDDEN-DELETE",
            head_name="Protected Household",
        )

        response = self.client.post(
            reverse("household_delete", args=[empty_household.pk])
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(
            Household.objects.filter(pk=empty_household.pk).exists()
        )

    def test_get_request_cannot_delete_household(self):
        empty_household = Household.objects.create(
            household_no="HH-GET-DELETE",
            head_name="GET Protection Test",
        )

        response = self.client.get(
            reverse("household_delete", args=[empty_household.pk])
        )

        self.assertEqual(response.status_code, 405)
        self.assertTrue(
            Household.objects.filter(pk=empty_household.pk).exists()
        )

    def test_successful_household_deletion_is_audited(self):
        empty_household = Household.objects.create(
            household_no="HH-AUDIT-DELETE",
            head_name="Audit Test Household",
        )
        household_id = str(empty_household.pk)

        response = self.client.post(
            reverse("household_delete", args=[empty_household.pk])
        )

        self.assertRedirects(response, reverse("households"))
        self.assertTrue(
            AuditLog.objects.filter(
                actor=self.user,
                action="DELETE",
                model_name="Household",
                object_id=household_id,
            ).exists()
        )

    def household_payload(self, **overrides):
        payload = {
            "household_no": "HH-CREATE-001",
            "head_name": "Maria Santos",
            "sitio_purok": "Purok 1",
            "address": "Sample Address",
            "notes": "Test household",
        }
        payload.update(overrides)
        return payload

    def test_authorized_user_can_create_household(self):
        response = self.client.post(
            reverse("household_create"),
            self.household_payload(),
        )

        self.assertRedirects(response, reverse("households"))

        household = Household.objects.get(
            household_no="HH-CREATE-001"
        )
        self.assertEqual(household.created_by, self.user)

        self.assertTrue(
            AuditLog.objects.filter(
                actor=self.user,
                action="CREATE",
                model_name="Household",
                object_id=str(household.pk),
            ).exists()
        )

    def test_authorized_user_can_edit_household(self):
        # Create a registered resident who will become the household head.
        new_head = Resident.objects.create(
            first_name="Updated",
            last_name="Household Head",
            household_no="HH-DETAIL-001",
            status="ACTIVE",
        )

        response = self.client.post(
            reverse("household_edit", args=[self.household.pk]),
            self.household_payload(
                household_no="HH-DETAIL-001",
                head_name=f"{new_head.first_name} {new_head.last_name}",
            ),
        )

        self.assertRedirects(response, reverse("households"))

        self.household.refresh_from_db()
        self.assertEqual(
            self.household.head_name,
            "Updated Household Head",
        )

        self.assertTrue(
            AuditLog.objects.filter(
                actor=self.user,
                action="UPDATE",
                model_name="Household",
                object_id=str(self.household.pk),
            ).exists()
        )


    def test_bhw_cannot_create_household(self):
        bhw = make_user("household_create_bhw", "BHW")
        self.client.force_login(bhw)

        response = self.client.post(
            reverse("household_create"),
            self.household_payload(),
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            Household.objects.filter(
                household_no="HH-CREATE-001"
            ).exists()
        )

    def test_bhw_cannot_edit_household(self):
        bhw = make_user("household_edit_bhw", "BHW")
        self.client.force_login(bhw)

        response = self.client.post(
            reverse("household_edit", args=[self.household.pk]),
            self.household_payload(
                household_no="HH-DETAIL-001",
                head_name="Unauthorized Change",
            ),
        )

        self.assertEqual(response.status_code, 403)

        self.household.refresh_from_db()
        self.assertEqual(self.household.head_name, "Maria Santos")

    def test_bhw_cannot_view_household_list(self):
        bhw = make_user("household_list_bhw", "BHW")
        self.client.force_login(bhw)

        response = self.client.get(reverse("households"))

        self.assertEqual(response.status_code, 403)

class HouseholdHeadValidationTests(TestCase):
    def test_matching_registered_household_head_is_valid(self):
        Resident.objects.create(
            first_name="Maria",
            middle_name="Dela",
            last_name="Cruz",
            suffix="",
            household_no="HH-HEAD-001",
            status="ACTIVE",
        )

        form = HouseholdForm(data={
            "household_no": "HH-HEAD-001",
            "head_name": "Maria Dela Cruz",
            "sitio_purok": "Purok 1",
            "address": "Sample address",
            "notes": "",
        })

        self.assertTrue(form.is_valid(), form.errors)

    def test_mismatched_registered_household_head_is_invalid(self):
        Resident.objects.create(
            first_name="Maria",
            middle_name="",
            last_name="Cruz",
            household_no="HH-HEAD-002",
            status="ACTIVE",
        )

        form = HouseholdForm(data={
            "household_no": "HH-HEAD-002",
            "head_name": "Pedro Santos",
            "sitio_purok": "Purok 1",
            "address": "Sample address",
            "notes": "",
        })

        self.assertFalse(form.is_valid())
        self.assertIn("head_name", form.errors)

    def test_household_without_registered_residents_is_valid(self):
        form = HouseholdForm(data={
            "household_no": "HH-HEAD-003",
            "head_name": "Pedro Santos",
            "sitio_purok": "Purok 2",
            "address": "Sample address",
            "notes": "",
        })

        self.assertTrue(form.is_valid(), form.errors)

    def test_household_head_name_extra_spaces_are_normalized(self):
        form = HouseholdForm(data={
            "household_no": "HH-HEAD-004",
            "head_name": "  Pedro   Santos  ",
            "sitio_purok": "Purok 2",
            "address": "Sample address",
            "notes": "",
        })

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data["head_name"],
            "Pedro Santos",
        )

class FiscalYearAutomationTests(TestCase):
    def test_automatic_closing_writes_audit_log(self):
        from core.models import AuditLog

        output = StringIO()

        call_command(
            "prepare_year_end_closing",
            year=self.fiscal_year,
            stdout=output,
        )

        closing = TreasuryYearEndClosing.objects.get(
            fiscal_year=self.fiscal_year
        )

        audit = AuditLog.objects.get(
            action="AUTO_PREPARED",
            model_name="TreasuryYearEndClosing",
            object_id=str(closing.pk),
        )

        self.assertIsNone(audit.actor)
        self.assertEqual(closing.status, "DRAFT")
        self.assertIn("DRAFT", audit.detail)
        self.assertIn(
            f"FY {self.fiscal_year}",
            audit.detail,
        )
    def setUp(self):
        from core.models import (
            BarangaySettings,
            TreasuryOpeningBalance,
            TreasuryYearEndClosing,
        )

        self.TreasuryOpeningBalance = TreasuryOpeningBalance
        self.TreasuryYearEndClosing = TreasuryYearEndClosing

        self.fiscal_year = timezone.localdate().year - 1
        self.previous_year = self.fiscal_year - 1

        # Create the previous approved closing.
        self.TreasuryYearEndClosing.objects.create(
            fiscal_year=self.previous_year,
            beginning_cash_on_hand=Decimal("1000.00"),
            ending_cash_on_hand=Decimal("1500.00"),
            status="APPROVED",
        )

        # Create the opening balance for the year being closed.
        self.TreasuryOpeningBalance.objects.create(
            fiscal_year=self.fiscal_year,
            beginning_cash_on_hand=Decimal("1500.00"),
            carried_forward_from=self.previous_year,
            remarks="Automated test opening balance.",
        )

    def run_command(self, dry_run=False):
        output = StringIO()

        call_command(
            "prepare_year_end_closing",
            year=self.fiscal_year,
            dry_run=dry_run,
            stdout=output,
        )

        return output.getvalue()

    def test_automatic_closing_creates_draft(self):
        self.run_command()

        closing = self.TreasuryYearEndClosing.objects.get(
            fiscal_year=self.fiscal_year
        )

        self.assertEqual(closing.status, "DRAFT")
        self.assertEqual(
            closing.beginning_cash_on_hand,
            Decimal("1500.00"),
        )
        self.assertEqual(
            closing.ending_cash_on_hand,
            Decimal("1500.00"),
        )
        self.assertIsNone(closing.prepared_by)
        self.assertIsNone(closing.approved_by)
        self.assertIsNone(closing.approved_at)

    def test_dry_run_does_not_create_closing(self):
        output = self.run_command(dry_run=True)

        self.assertIn("DRY RUN", output)

        self.assertFalse(
            self.TreasuryYearEndClosing.objects.filter(
                fiscal_year=self.fiscal_year
            ).exists()
        )

    def test_unapproved_previous_closing_is_rejected(self):
        previous = self.TreasuryYearEndClosing.objects.get(
            fiscal_year=self.previous_year
        )

        previous.status = "DRAFT"
        previous.save(update_fields=["status", "updated_at"])

        with self.assertRaises(CommandError):
            self.run_command()

        self.assertFalse(
            self.TreasuryYearEndClosing.objects.filter(
                fiscal_year=self.fiscal_year
            ).exists()
        )

    def test_missing_opening_balance_is_rejected(self):
        self.TreasuryOpeningBalance.objects.filter(
            fiscal_year=self.fiscal_year
        ).delete()

        with self.assertRaises(CommandError):
            self.run_command()

        self.assertFalse(
            self.TreasuryYearEndClosing.objects.filter(
                fiscal_year=self.fiscal_year
            ).exists()
        )

    def test_existing_closing_is_not_overwritten(self):
        existing = self.TreasuryYearEndClosing.objects.create(
            fiscal_year=self.fiscal_year,
            beginning_cash_on_hand=Decimal("1500.00"),
            ending_cash_on_hand=Decimal("1800.00"),
            status="DRAFT",
            remarks="Existing closing test.",
        )

        with self.assertRaises(CommandError):
            self.run_command()

        existing.refresh_from_db()

        self.assertEqual(existing.status, "DRAFT")
        self.assertEqual(
            existing.ending_cash_on_hand,
            Decimal("1800.00"),
        )

class FiscalYearInitializationTests(TestCase):
    def setUp(self):
        self.fiscal_year = timezone.localdate().year + 1
        self.previous_year = self.fiscal_year - 1

        self.settings_obj = BarangaySettings.objects.create(
            active_fiscal_year=timezone.localdate().year
        )

        TreasuryYearEndClosing.objects.create(
            fiscal_year=self.previous_year,
            beginning_cash_on_hand=Decimal("1000.00"),
            ending_cash_on_hand=Decimal("2500.00"),
            status="APPROVED",
        )

        self.output = StringIO()

    def run_command(self, *args, **kwargs):
        call_command(
            "initialize_fiscal_year",
            *args,
            stdout=self.output,
            **kwargs,
        )

    def test_initialization_creates_opening_balance_and_activates_year(self):
        self.run_command(year=self.fiscal_year)

        opening = TreasuryOpeningBalance.objects.get(
            fiscal_year=self.fiscal_year
        )

        self.settings_obj.refresh_from_db()

        self.assertEqual(
            opening.beginning_cash_on_hand,
            Decimal("2500.00"),
        )
        self.assertEqual(opening.carried_forward_from, self.previous_year)
        self.assertEqual(
            self.settings_obj.active_fiscal_year,
            self.fiscal_year,
        )

    def test_dry_run_does_not_create_or_activate(self):
        original_active_year = self.settings_obj.active_fiscal_year

        self.run_command(year=self.fiscal_year, dry_run=True)

        self.assertFalse(
            TreasuryOpeningBalance.objects.filter(
                fiscal_year=self.fiscal_year
            ).exists()
        )

        self.settings_obj.refresh_from_db()

        self.assertEqual(
            self.settings_obj.active_fiscal_year,
            original_active_year,
        )

    def test_no_activate_creates_balance_without_changing_active_year(self):
        original_active_year = self.settings_obj.active_fiscal_year

        self.run_command(year=self.fiscal_year, no_activate=True)

        self.assertTrue(
            TreasuryOpeningBalance.objects.filter(
                fiscal_year=self.fiscal_year,
                beginning_cash_on_hand=Decimal("2500.00"),
            ).exists()
        )

        self.settings_obj.refresh_from_db()

        self.assertEqual(
            self.settings_obj.active_fiscal_year,
            original_active_year,
        )

    def test_existing_matching_opening_balance_is_verified(self):
        TreasuryOpeningBalance.objects.create(
            fiscal_year=self.fiscal_year,
            beginning_cash_on_hand=Decimal("2500.00"),
            carried_forward_from=self.previous_year,
        )

        self.run_command(year=self.fiscal_year)

        self.assertEqual(
            TreasuryOpeningBalance.objects.filter(
                fiscal_year=self.fiscal_year
            ).count(),
            1,
        )

    def test_mismatched_existing_opening_balance_is_rejected(self):
        TreasuryOpeningBalance.objects.create(
            fiscal_year=self.fiscal_year,
            beginning_cash_on_hand=Decimal("1800.00"),
            carried_forward_from=self.previous_year,
        )

        with self.assertRaises(CommandError):
            self.run_command(year=self.fiscal_year)

    def test_unapproved_previous_closing_is_rejected(self):
        TreasuryYearEndClosing.objects.filter(
            fiscal_year=self.previous_year
        ).update(status="DRAFT")

        with self.assertRaises(CommandError):
            self.run_command(year=self.fiscal_year)

    def test_missing_previous_closing_is_rejected(self):
        TreasuryYearEndClosing.objects.filter(
            fiscal_year=self.previous_year
        ).delete()

        with self.assertRaises(CommandError):
            self.run_command(year=self.fiscal_year)


class TreasuryCalculationTests(TestCase):

    def setUp(self):
        from datetime import datetime
        from django.utils import timezone
        from core.models import (
            FinancialTransaction,
            CertificateRequest,
            CashManagement,
        )

        self.FinancialTransaction = FinancialTransaction
        self.CertificateRequest = CertificateRequest
        self.CashManagement = CashManagement
        self.fiscal_year = timezone.localdate().year - 1

        self.transaction_date = timezone.localdate().replace(
            year=self.fiscal_year,
            month=6,
            day=15,
        )

        self.payment_received_at = timezone.make_aware(
            datetime(self.fiscal_year, 6, 15, 10, 0)
        )

    def create_transaction(self, **kwargs):
        defaults = {
            "transaction_date": self.transaction_date,
            "kind": "COLLECTION",
            "description": "Test Treasury Collection",
            "amount": Decimal("500.00"),
            "status": "POSTED",
        }
        defaults.update(kwargs)

        return self.FinancialTransaction.objects.create(**defaults)

    def create_cash_management(self, **kwargs):
        defaults = {
            "transaction_date": self.transaction_date,
            "transaction_type": "BANK_DEPOSIT",
            "description": "Test Cash Management Entry",
            "amount": Decimal("50.00"),
            "status": "VERIFIED",
        }
        defaults.update(kwargs)

        return self.CashManagement.objects.create(**defaults)

    def test_certificate_fee_is_counted_only_once(self):
        from core.treasury import calculate_year_end_closing

        self.create_transaction(
            description="Regular Barangay Collection",
            amount=Decimal("500.00"),
        )

        self.CertificateRequest.objects.create(
            resident=None,
            certificate_type="RESIDENCY",
            purpose="Testing",
            status="APPROVED",
            fee_amount=Decimal("100.00"),
            payment_received_at=self.payment_received_at,
            receipt_number="TEST-CERT-001",
        )

        self.create_transaction(
            description="Certificate Fee - Residency",
            amount=Decimal("100.00"),
            receipt_reference="TEST-CERT-001",
        )

        result = calculate_year_end_closing(
            self.fiscal_year,
            Decimal("1000.00"),
        )

        self.assertEqual(
            result["financial_collections"],
            Decimal("500.00"),
        )

        self.assertEqual(
            result["certificate_collections"],
            Decimal("100.00"),
        )

        self.assertEqual(
            result["total_collections"],
            Decimal("600.00"),
        )

        self.assertEqual(
            result["ending_cash_on_hand"],
            Decimal("1600.00"),
        )

    def test_cash_on_hand_calculation(self):
        from core.treasury import calculate_year_end_closing

        self.create_transaction(
            description="Regular Cash Collection",
            amount=Decimal("500.00"),
        )

        self.create_transaction(
            kind="DISBURSEMENT",
            description="Cash Disbursement",
            amount=Decimal("75.00"),
            payment_source="CASH",
        )

        self.create_transaction(
            kind="DISBURSEMENT",
            description="Bank Disbursement",
            amount=Decimal("900.00"),
            payment_source="BANK",
        )

        self.create_transaction(
            kind="ADJUSTMENT",
            description="Cash Adjustment Increase",
            amount=Decimal("20.00"),
            adjustment_direction="INCREASE",
        )

        self.create_transaction(
            kind="ADJUSTMENT",
            description="Cash Adjustment Decrease",
            amount=Decimal("10.00"),
            adjustment_direction="DECREASE",
        )

        self.create_cash_management(
            transaction_type="BANK_DEPOSIT",
            amount=Decimal("50.00"),
        )

        self.create_cash_management(
            transaction_type="CASH_DEDUCTION",
            amount=Decimal("25.00"),
        )

        result = calculate_year_end_closing(
            self.fiscal_year,
            Decimal("1000.00"),
        )

        self.assertEqual(
            result["financial_collections"],
            Decimal("500.00"),
        )

        self.assertEqual(
            result["cash_disbursements"],
            Decimal("75.00"),
        )

        self.assertEqual(
            result["verified_deposits"],
            Decimal("50.00"),
        )

        self.assertEqual(
            result["verified_deductions"],
            Decimal("25.00"),
        )

        self.assertEqual(
            result["adjustment_increases"],
            Decimal("20.00"),
        )

        self.assertEqual(
            result["adjustment_decreases"],
            Decimal("10.00"),
        )

        self.assertEqual(
            result["ending_cash_on_hand"],
            Decimal("1360.00"),
        )
