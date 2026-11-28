import uuid
from decimal import Decimal
from django.db import models


class Entity(models.Model):
    """Represents a business or company (supports multi-company out of the box)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    bin_number = models.CharField(
        max_length=20, blank=True, help_text="NBR 13-digit Business Identification Number"
    )
    currency = models.CharField(max_length=3, default="BDT")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "Entities"

    def __str__(self):
        return self.name


class FiscalYear(models.Model):
    """Bangladesh standard fiscal year runs July 1 to June 30."""
    entity = models.ForeignKey(Entity, on_delete=models.CASCADE, related_name="fiscal_years")
    name = models.CharField(max_length=30)  # e.g., "FY 2026-2027"
    start_date = models.DateField()
    end_date = models.DateField()
    is_closed = models.BooleanField(default=False)

    class Meta:
        unique_together = ("entity", "name")

    def __str__(self):
        return f"{self.entity.name} - {self.name}"


class Account(models.Model):
    """Chart of Accounts item."""
    class AccountType(models.TextChoices):
        ASSET = "ASSET", "Asset"             # Cash, bKash, Nagad, Bank, Receivable
        LIABILITY = "LIABILITY", "Liability" # VAT Payable, Loans, Accounts Payable
        EQUITY = "EQUITY", "Equity"          # Owner's Capital, Retained Earnings
        INCOME = "INCOME", "Income"          # Sales, Service Revenue
        EXPENSE = "EXPENSE", "Expense"       # Rent, Salaries, Internet, Delivery

    entity = models.ForeignKey(Entity, on_delete=models.CASCADE, related_name="accounts")
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=150)
    account_type = models.CharField(max_length=20, choices=AccountType.choices)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ("entity", "code")
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} - {self.name}"


class JournalEntry(models.Model):
    """Groups balanced debit and credit lines into one atomic business event."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity = models.ForeignKey(Entity, on_delete=models.CASCADE, related_name="journal_entries")
    fiscal_year = models.ForeignKey(FiscalYear, on_delete=models.PROTECT, related_name="journal_entries")
    date = models.DateField()
    description = models.CharField(max_length=255)
    reference = models.CharField(
        max_length=100, blank=True, help_text="Invoice #, bKash TrxID, or Voucher #"
    )
    is_posted = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "Journal Entries"
        ordering = ["-date", "-created_at"]

    def __str__(self):
        return f"{self.date} | {self.description}"


class TransactionLine(models.Model):
    """Individual Debit or Credit leg of a JournalEntry."""
    class EntryType(models.TextChoices):
        DEBIT = "DEBIT", "Debit"
        CREDIT = "CREDIT", "Credit"

    journal_entry = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="transactions")
    entry_type = models.CharField(max_length=6, choices=EntryType.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    note = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"{self.entry_type} {self.amount} BDT -> {self.account.name}"
class Customer(models.Model):
    """Client or buyer in Bangladesh (with optional NBR BIN for B2B Mushak 6.3)."""
    entity = models.ForeignKey(Entity, on_delete=models.CASCADE, related_name="customers")
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=30, blank=True)
    bin_number = models.CharField(max_length=20, blank=True, help_text="Buyer's 13-digit NBR BIN (if B2B)")
    address = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Invoice(models.Model):
    """Sales Invoice that links directly to a posted JournalEntry."""
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PAID = "PAID", "Paid"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity = models.ForeignKey(Entity, on_delete=models.CASCADE, related_name="invoices")
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="invoices")
    invoice_number = models.CharField(max_length=50)  # e.g., INV-2026-001
    issue_date = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    journal_entry = models.OneToOneField(
        JournalEntry, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoice"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("entity", "invoice_number")
        ordering = ["-issue_date", "-created_at"]

    @property
    def subtotal(self) -> Decimal:
        return sum((item.line_subtotal for item in self.items.all()), Decimal("0.00"))

    @property
    def total_vat(self) -> Decimal:
        return sum((item.vat_amount for item in self.items.all()), Decimal("0.00"))

    @property
    def grand_total(self) -> Decimal:
        return self.subtotal + self.total_vat

    def __str__(self):
        return f"{self.invoice_number} - {self.customer.name}"


class InvoiceItem(models.Model):
    """Individual line item on an Invoice with Bangladesh NBR VAT rate."""
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1.00"))
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    vat_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("15.00"))

    @property
    def line_subtotal(self) -> Decimal:
        return (self.quantity * self.unit_price).quantize(Decimal("0.01"))

    @property
    def vat_amount(self) -> Decimal:
        return (self.line_subtotal * self.vat_rate / Decimal("100.00")).quantize(Decimal("0.01"))

    @property
    def line_total(self) -> Decimal:
        return self.line_subtotal + self.vat_amount

