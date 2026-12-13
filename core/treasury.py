
from decimal import Decimal

from django.db.models import Sum

from .models import (
    FinancialTransaction,
    CertificateRequest,
    CashManagement,
)


ZERO = Decimal("0.00")


def calculate_year_end_closing(fiscal_year, beginning_cash_on_hand):
    """
    Calculate the ending physical Cash on Hand for a fiscal year.

    Only posted/reconciled financial transactions and verified
    Cash Management transactions are included.
    """

    beginning_cash_on_hand = (
        beginning_cash_on_hand
        if beginning_cash_on_hand is not None
        else ZERO
    )


    # 1. Financial collections, excluding certificate fees.
    certificate_receipts = (
        CertificateRequest.objects.filter(
            payment_received_at__isnull=False,
            payment_received_at__year=fiscal_year,
            fee_amount__gt=0,
            status__in=["APPROVED", "ISSUED"],
            receipt_number__isnull=False,
        )
        .values_list("receipt_number", flat=True)
    )

    financial_collections = (
        FinancialTransaction.objects.filter(
            transaction_date__year=fiscal_year,
            kind="COLLECTION",
            status__in=["POSTED", "RECONCILED"],
        )
        .exclude(description__startswith="Certificate Fee")
        .exclude(receipt_reference__in=certificate_receipts)
        .aggregate(total=Sum("amount"))["total"]
        or ZERO
    )


    # 2. Paid certificate fees.
    certificate_collections = (
        CertificateRequest.objects.filter(
            payment_received_at__isnull=False,
            payment_received_at__year=fiscal_year,
            fee_amount__gt=0,
            status__in=["APPROVED", "ISSUED"],
        )
        .aggregate(total=Sum("fee_amount"))["total"]
        or ZERO
    )

    total_collections = (
        financial_collections + certificate_collections
    )

    # 3. Cash disbursements only.
    cash_disbursements = (
        FinancialTransaction.objects.filter(
            transaction_date__year=fiscal_year,
            kind="DISBURSEMENT",
            payment_source="CASH",
            status__in=["POSTED", "RECONCILED"],
        )
        .aggregate(total=Sum("amount"))["total"]
        or ZERO
    )

    # 4. Verified bank deposits.
    verified_deposits = (
        CashManagement.objects.filter(
            transaction_date__year=fiscal_year,
            transaction_type="BANK_DEPOSIT",
            status="VERIFIED",
        )
        .aggregate(total=Sum("amount"))["total"]
        or ZERO
    )

    # 5. Verified cash deductions.
    verified_deductions = (
        CashManagement.objects.filter(
            transaction_date__year=fiscal_year,
            transaction_type="CASH_DEDUCTION",
            status="VERIFIED",
        )
        .aggregate(total=Sum("amount"))["total"]
        or ZERO
    )

    # 6. Posted or reconciled cash adjustments.
    adjustment_increases = (
        FinancialTransaction.objects.filter(
            transaction_date__year=fiscal_year,
            kind="ADJUSTMENT",
            adjustment_direction="INCREASE",
            status__in=["POSTED", "RECONCILED"],
        )
        .aggregate(total=Sum("amount"))["total"]
        or ZERO
    )

    adjustment_decreases = (
        FinancialTransaction.objects.filter(
            transaction_date__year=fiscal_year,
            kind="ADJUSTMENT",
            adjustment_direction="DECREASE",
            status__in=["POSTED", "RECONCILED"],
        )
        .aggregate(total=Sum("amount"))["total"]
        or ZERO
    )

    # 7. Calculate ending physical cash on hand.
    ending_cash_on_hand = (
        beginning_cash_on_hand
        + total_collections
        - cash_disbursements
        - verified_deposits
        - verified_deductions
        + adjustment_increases
        - adjustment_decreases
    )

    return {
        "fiscal_year": fiscal_year,
        "beginning_cash_on_hand": beginning_cash_on_hand,
        "financial_collections": financial_collections,
        "certificate_collections": certificate_collections,
        "total_collections": total_collections,
        "cash_disbursements": cash_disbursements,
        "verified_deposits": verified_deposits,
        "verified_deductions": verified_deductions,
        "adjustment_increases": adjustment_increases,
        "adjustment_decreases": adjustment_decreases,
        "ending_cash_on_hand": ending_cash_on_hand,
    }
