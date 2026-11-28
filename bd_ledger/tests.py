from datetime import date
from decimal import Decimal
from django.test import TestCase
from django.core.exceptions import ValidationError
from .models import Entity, FiscalYear, Account, Customer, Invoice, InvoiceItem
from .services import (
    create_journal_entry,
    create_bd_sale_with_vat,
    reverse_journal_entry,
    mark_invoice_paid,
    reconcile_mfs_payment,
)
from .selectors import get_trial_balance, get_balance_sheet


class BDLedgerTests(TestCase):
    def setUp(self):
        self.entity = Entity.objects.create(name="Dhaka Cloud Ltd.", bin_number="001234567-0101")
        self.fy = FiscalYear.objects.create(
            entity=self.entity,
            name="FY 2026-2027",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 6, 30),
        )
        self.bkash = Account.objects.create(
            entity=self.entity, code="1020", name="bKash Merchant", account_type=Account.AccountType.ASSET
        )
        self.vat_payable = Account.objects.create(
            entity=self.entity, code="2100", name="NBR VAT Payable", account_type=Account.AccountType.LIABILITY
        )
        self.sales = Account.objects.create(
            entity=self.entity, code="4010", name="Sales Revenue", account_type=Account.AccountType.INCOME
        )
        self.mfs_fee = Account.objects.create(
            entity=self.entity, code="5050", name="MFS Fee", account_type=Account.AccountType.EXPENSE
        )

    def test_vat_sale_and_balance_sheet(self):
        create_bd_sale_with_vat(
            entity=self.entity,
            date=date(2026, 11, 28),
            description="SaaS Subscription",
            payment_account=self.bkash,
            revenue_account=self.sales,
            base_amount=Decimal("1000.00"),
            vat_rate=Decimal("15.00"),
        )
        bs = get_balance_sheet(entity=self.entity)
        self.assertTrue(bs["is_balanced"])
        self.assertEqual(bs["total_assets"], Decimal("1150.00"))
        self.assertEqual(bs["total_liabilities"], Decimal("150.00"))

    def test_reversal_cancels_entry(self):
        entry = create_journal_entry(
            entity=self.entity,
            date=date(2026, 11, 28),
            description="Mistake Entry",
            lines=[
                {"account": self.bkash, "entry_type": "DEBIT", "amount": Decimal("500.00")},
                {"account": self.sales, "entry_type": "CREDIT", "amount": Decimal("500.00")},
            ],
        )
        reverse_journal_entry(journal_entry=entry, reversal_date=date(2026, 11, 28))
        tb = get_trial_balance(entity=self.entity)
        self.assertTrue(tb["is_balanced"])
        self.assertEqual(tb["grand_debit"], Decimal("1000.00"))
        self.assertEqual(tb["grand_credit"], Decimal("1000.00"))
        for row in tb["rows"]:
            self.assertEqual(row["net_balance"], Decimal("0.00"))


    def test_invoice_auto_posts_to_ledger(self):
        customer = Customer.objects.create(entity=self.entity, name="Acme BD Ltd.")
        invoice = Invoice.objects.create(
            entity=self.entity,
            customer=customer,
            invoice_number="INV-2026-0001",
            issue_date=date(2026, 11, 28),
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            description="Web Design",
            quantity=Decimal("1"),
            unit_price=Decimal("2000.00"),
            vat_rate=Decimal("15.00"),
        )
        mark_invoice_paid(invoice=invoice, payment_account=self.bkash)
        self.assertEqual(invoice.status, Invoice.Status.PAID)
        self.assertIsNotNone(invoice.journal_entry)

    def test_mfs_webhook_reconciliation_and_duplicate_block(self):
        reconcile_mfs_payment(
            entity=self.entity,
            provider="bkash",
            trx_id="TRX12345",
            gross_amount=Decimal("1000.00"),
            gateway_fee_percent=Decimal("1.50"),
            tx_date=date(2026, 11, 28),
        )
        with self.assertRaises(ValidationError):
            reconcile_mfs_payment(
                entity=self.entity,
                provider="bkash",
                trx_id="TRX12345",
                gross_amount=Decimal("1000.00"),
                tx_date=date(2026, 11, 28),
            )
    def test_b2b_payment_with_vds_and_ait(self):
        from .services import record_b2b_payment_with_vds_ait

        bank = Account.objects.create(entity=self.entity, code="1040", name="Bank", account_type=Account.AccountType.ASSET)
        ar = Account.objects.create(entity=self.entity, code="1100", name="AR", account_type=Account.AccountType.ASSET)
        vds = Account.objects.create(entity=self.entity, code="1110", name="VDS Rec", account_type=Account.AccountType.ASSET)
        ait = Account.objects.create(entity=self.entity, code="1120", name="AIT Rec", account_type=Account.AccountType.ASSET)

        entry = record_b2b_payment_with_vds_ait(
            entity=self.entity,
            date=date(2026, 11, 28),
            total_invoice_amount=Decimal("11500.00"),
            vds_deducted=Decimal("1500.00"),
            ait_deducted=Decimal("500.00"),
            bank_account=bank,
            ar_account=ar,
            vds_receivable_account=vds,
            ait_receivable_account=ait,
            reference="INV-2026-009",
        )
        self.assertEqual(entry.lines.count(), 4)
